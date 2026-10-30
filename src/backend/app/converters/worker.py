"""Сервер наблюдает за процессом и читает его прогресс."""

import json
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.converters.process import run
from app.errors import ConversionError
from app.execution import Cancelled, cancellation_event, check_cancelled, task_context
from app.execution_plan import ExecutionPlan
from app.input_files import ConversionInput, bind_files
from app.resources import ResourceBudget, requirements
from app.temporary_files import temporary_directory as TemporaryDirectory
from app.timeouts import ProgressWatchdog, operation_timeout

MIN_PARALLEL_BYTES = 16 * 1024 * 1024
_budget = None
_budget_lock = threading.Lock()


def resource_budget():
    global _budget
    with _budget_lock:
        if _budget is None:
            _budget = ResourceBudget()
        return _budget


class WorkerError(ConversionError):
    def __init__(self, failure):
        info = failure.get("message_info") or {}
        super().__init__(failure["message"], code=info.get("code"), parameters=info.get("parameters"))
        self.failure = failure


class BatchResult(list):
    def __init__(self, paths=(), failures=()):
        super().__init__(paths)
        self.failures = list(failures)


def convert(source, output, target, options, on_progress):
    result = convert_many([(source, output)], target, options, on_progress)
    if not result and result.failures:
        raise WorkerError(result.failures[0])
    return result


def convert_many(items, target, options, on_progress):
    from app.compression_budget import allocate

    bound = bind_files([source.name for source, _ in items], options, "direct")
    files = [
        item.file if isinstance(item, ConversionInput) else bound[index] for index, item in enumerate(items)
    ]
    items = [(source, output) for source, output in items]
    targets = (
        allocate(
            [source.stat().st_size for source, _ in items],
            options.compression_total_bytes,
            options.compression_target_bytes,
        )
        if options.operation == "compress" and options.compression_total_bytes
        else []
    )
    plan = ExecutionPlan(files=files, input_targets=targets)
    budget = resource_budget()
    needs = [requirements(source, target) for source, _ in items]
    light = [index for index, (_, heavy) in enumerate(needs) if not heavy]
    heavy = [index for index, (_, heavy) in enumerate(needs) if heavy]
    size = sum(items[index][0].stat().st_size for index in light)
    lanes = min(budget.slots, len(light), max(1, (size + MIN_PARALLEL_BYTES - 1) // MIN_PARALLEL_BYTES))
    groups = [light[lane::lanes] for lane in range(lanes)] if light else []
    if heavy:
        groups.append(heavy)
    abort = threading.Event()
    original_event = cancellation_event()
    progress_lock = threading.Lock()
    fractions = [0.0] * len(items)
    results = [None] * len(items)
    failures = []

    class Cancellation:
        def is_set(self):
            return abort.is_set() or (original_event is not None and original_event.is_set())

    def execute(indices):
        with task_context(Cancellation()):
            memory = max(needs[index][0] for index in indices)
            is_heavy = any(needs[index][1] for index in indices)
            with budget.reserve(memory, is_heavy):

                def progress(value):
                    position = indices[max(0, min(len(indices) - 1, value.get("index", 0)))]
                    with progress_lock:
                        fraction = value.get("fraction")
                        if fraction is not None:
                            fractions[position] = max(fractions[position], min(1.0, max(0.0, fraction)))
                        on_progress({**value, "index": position, "overall": sum(fractions) / len(items)})

                paths = _convert_group(
                    [items[index] for index in indices],
                    target,
                    options,
                    progress,
                    plan.select(indices),
                )
                with progress_lock:
                    failures.extend(
                        {**item, "index": indices[item["index"]]} for item in getattr(paths, "failures", [])
                    )
                for index, outputs in zip(indices, paths, strict=True):
                    results[index] = outputs

    failure = None
    with ThreadPoolExecutor(max_workers=len(groups), thread_name_prefix="conversion-lane") as executor:
        futures = [executor.submit(execute, indices) for indices in groups]
        for future in as_completed(futures):
            try:
                future.result()
            except BaseException as exc:
                if failure is None or (isinstance(failure, Cancelled) and not isinstance(exc, Cancelled)):
                    failure = exc
                abort.set()
    check_cancelled()
    if failure is not None:
        raise failure
    return BatchResult(
        [path for outputs in results for path in outputs], sorted(failures, key=lambda item: item["index"])
    )


def _convert_group(items, target, options, on_progress, plan=None):
    # Protocol files must never share names or lifetimes with user outputs.
    # Each lane owns its directory; cleanup also runs on cancellation/failure.
    with TemporaryDirectory(prefix="forma-worker-") as temporary:
        return _run_group(items, target, options, on_progress, Path(temporary), plan or ExecutionPlan())


def _run_group(items, target, options, on_progress, folder, plan):
    request = folder / "request.json"
    progress, result = folder / "progress.json", folder / "result.json"
    request.write_text(
        json.dumps(
            {
                "items": [
                    {"source": str(source.resolve()), "output": str(output.resolve())}
                    for source, output in items
                ],
                "target": target,
                "options": options.model_dump(),
                "plan": plan.model_dump(),
                "progress": str(progress.resolve()),
                "result": str(result.resolve()),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prefix = (
        [sys.executable, "--conversion-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "app.conversion_worker"]
    )
    previous = None
    previous_items = {}
    watchdog = ProgressWatchdog()
    limits = [operation_timeout(source, target) for source, _ in items]
    current_index, started = 0, time.monotonic()

    def poll():
        nonlocal previous, current_index, started
        try:
            value = progress.read_text(encoding="utf-8")
            if value != previous:
                update = json.loads(value)
                index = update.get("index", 0)
                if index != current_index:
                    current_index, started = index, time.monotonic()
                watchdog.observe(index, update.get("fraction"))
                for item in update.get("files", [update]):
                    item_index = item.get("index", 0)
                    if not isinstance(item_index, int) or not 0 <= item_index < len(items):
                        raise ConversionError(
                            "Некорректный индекс прогресса файла.", code="worker_index_invalid"
                        )
                    if previous_items.get(item_index) != item:
                        on_progress(item)
                        previous_items[item_index] = item
                previous = value
        except (OSError, ValueError):
            pass
        watchdog.check()
        if time.monotonic() - started > limits[current_index]:
            raise ConversionError(
                f"Превышено допустимое время обработки файла ({limits[current_index] / 60:g} мин).",
                code="worker_input_timeout",
                parameters={"minutes": f"{limits[current_index] / 60:g}"},
            )

    process = run(
        [*prefix, str(request.resolve())],
        timeout=sum(limits),
        check=False,
        isolated=True,
        on_poll=poll,
    )
    poll()
    if not result.is_file():
        logging.getLogger(__name__).error(
            "Worker exited with code %s: %s",
            process.returncode,
            process.stderr.decode(errors="replace")[-4000:],
        )
        raise ConversionError(
            "Движок завершился без результата. Проверьте файл и доступную память.",
            code="worker_result_missing",
        )
    payload = json.loads(result.read_text(encoding="utf-8"))
    # Final snapshot is authoritative even if the last atomic progress write was blocked by Windows.
    for item in payload.get("progress", []):
        item_index = item.get("index", 0)
        if not isinstance(item_index, int) or not 0 <= item_index < len(items):
            raise ConversionError(
                "Некорректный индекс итогового прогресса.", code="worker_final_index_invalid"
            )
        if previous_items.get(item_index) != item:
            on_progress(item)
    if "error" in payload:
        logging.getLogger(__name__).warning(
            "Worker details: %s", process.stderr.decode(errors="replace")[-4000:]
        )
        raise WorkerError(payload["error"])
    paths = [Path(value) for value in payload["outputs"]]
    allowed = [output.parent.resolve() for _, output in items]
    failures = payload.get("failures", [])
    failed_indices = {item["index"] for item in failures}
    if any(not isinstance(index, int) or not 0 <= index < len(items) for index in failed_indices):
        raise ConversionError("Движок вернул некорректные ошибки файлов.", code="worker_failures_invalid")
    if (not paths and not failures) or any(
        not any(path.resolve().is_relative_to(root) for root in allowed) for path in paths
    ):
        raise ConversionError("Движок вернул некорректные пути результатов.", code="worker_paths_invalid")
    groups = [[Path(value) for value in group] for group in payload["groups"]]
    if len(groups) != len(items) or [path for group in groups for path in group] != paths:
        raise ConversionError("Движок вернул некорректный порядок результатов.", code="worker_order_invalid")
    if any(
        (not group) != (index in failed_indices)
        or any(not path.resolve().is_relative_to(root) for path in group)
        for index, (group, root) in enumerate(zip(groups, allowed, strict=True))
    ):
        raise ConversionError("Движок вернул некорректные пути результатов.", code="worker_paths_invalid")
    for notice in payload.get("warnings", []):
        on_progress(
            {
                "index": notice["index"],
                "fraction": 1,
                "detail": notice["message"],
                "warning": notice["message"],
                "warning_info": notice.get("message_info"),
            }
        )
    return BatchResult(groups, failures)
