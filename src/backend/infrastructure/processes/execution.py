"""Отмена задания и прогресс между процессами движков и сервером."""

import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from domain.errors import Cancelled as Cancelled
from domain.notices import warning_record
from services.ports import CancellationToken

_local = threading.local()


@contextmanager
def task_context(event: CancellationToken | None):
    previous = getattr(_local, "cancel", None)
    _local.cancel = event
    try:
        yield
    finally:
        _local.cancel = previous


def check_cancelled():
    event = getattr(_local, "cancel", None)
    if event and event.is_set():
        raise Cancelled("Задание отменено.", code="task_cancelled")


def cancellation_event():
    return getattr(_local, "cancel", None)


def warn(message, *, code=None, parameters=None):
    notices = getattr(_local, "notices", None)
    if notices is None:
        notices = _local.notices = []
    notices.append(warning_record(message, code=code, parameters=parameters))


def take_warnings():
    return [record["message"] for record in take_warning_records()]


def take_warning_records():
    notices = getattr(_local, "notices", [])
    _local.notices = []
    return notices


def in_conversion_worker():
    return os.environ.get("FORMA_CONVERSION_WORKER") == "1"


def progress_snapshot():
    return [dict(item) for item in getattr(_local, "progress_items", {}).values()]


def report(
    fraction: float | None,
    detail: str,
    *,
    state=None,
    failure=None,
    output_size=None,
    media_elapsed=None,
    media_duration=None,
    eta_seconds=None,
    code=None,
    parameters=None,
):
    path = os.environ.get("FORMA_PROGRESS_FILE")
    if path:
        destination = Path(path)
        temporary = destination.with_suffix(".tmp")
        if getattr(_local, "progress_file", None) != path:
            _local.progress_file, _local.progress_items = path, {}
        index = int(os.environ.get("FORMA_PROGRESS_INDEX", "0"))
        previous = _local.progress_items.get(index, {})
        item = {
            "index": index,
            "fraction": fraction,
            "detail": detail,
            "message_info": {"code": code, "parameters": dict(parameters or {})} if code else None,
            "state": state or previous.get("state", "running"),
            "started_at": previous.get("started_at", time.time()),
            "media_elapsed": media_elapsed,
            "media_duration": media_duration,
            "eta_seconds": eta_seconds,
        }
        if state in ("converted", "failed"):
            item["finished_at"] = time.time()
        if failure is not None:
            item["failure"] = failure
        if output_size is not None:
            item["output_size"] = output_size
        _local.progress_items[index] = item
        try:
            temporary.write_text(
                json.dumps(
                    {**item, "files": list(_local.progress_items.values())},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            temporary.replace(destination)
        except OSError:
            pass  # Пропущенное обновление прогресса не должно ломать конвертацию.
