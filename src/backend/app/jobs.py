"""Queue scheduling, cancellation and retry. See job_history/execution/downloads for other concerns."""

import json
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.config import MAX_JOBS
from app.errors import ConversionError
from app.input_progress import finish_inputs
from app.job_downloads import JobDownloads
from app.job_execution import JobExecution
from app.job_history import JobHistory
from app.local_files import check_admission
from app.models import InputProgress, Job, Options


class JobStore(JobHistory, JobExecution, JobDownloads):
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="converter")
        self.jobs: dict[str, Job] = {}
        self.on_completed = None
        self._events = {}
        self._futures = {}
        self._downloads = {}
        self._archive_locks = {}
        self._load_history()

    def reserve(self) -> str:
        with self.lock:
            # Учитываем также ещё загружаемые запросы: число папок ограничивает очередь.
            active = sum(j.status in ("queued", "running", "cancelling") for j in self.jobs.values())
            uploading = sum(1 for path in self.root.iterdir() if path.is_dir() and path.name not in self.jobs)
            if active + uploading >= MAX_JOBS:
                raise ConversionError("Очередь заполнена. Дождитесь завершения текущих заданий.")
            identifier = uuid.uuid4().hex
            (self.root / identifier / "input").mkdir(parents=True)
            return identifier

    def submit(
        self,
        identifier: str,
        sources: list[Path],
        names: list[str],
        target: str,
        options: Options,
        *,
        local_input=False,
    ) -> Job:
        job = Job(
            id=identifier,
            target=target,
            names=names,
            created_at=time.time(),
            options=options,
            local_input=local_input,
            input_size=sum(path.stat().st_size for path in sources),
            input_progress=[
                InputProgress(index=index, input_size=path.stat().st_size)
                for index, path in enumerate(sources)
            ],
        )
        with self.lock:
            self.jobs[identifier] = job
            self._save(job)
            self._events[identifier] = threading.Event()
            self._futures[identifier] = self.executor.submit(
                self._process, identifier, sources, names, target, options
            )
        return job.model_copy(deep=True)

    def submit_local(self, records, names, target, options):
        check_admission(records, names, target, options, self.root)
        identifier = self.reserve()
        try:
            (self.root / identifier / "local-inputs.json").write_text(
                json.dumps(records, ensure_ascii=False), encoding="utf-8"
            )
            return self.submit(
                identifier, [Path(item["path"]) for item in records], names, target, options, local_input=True
            )
        except BaseException:
            shutil.rmtree(self.root / identifier, ignore_errors=True)
            raise

    def _snapshot(self, job):
        result = job.model_copy(deep=True)
        if job.status == "queued":
            queue = sorted(
                (j for j in self.jobs.values() if j.status == "queued"), key=lambda j: j.created_at
            )
            result.queue_position = next(index + 1 for index, item in enumerate(queue) if item.id == job.id)
        return result

    def retry(self, identifier):
        with self.lock:
            job = self.jobs[identifier]
            indices = [item.index for item in job.failures] if job.failures else list(range(len(job.names)))
            selected_sources = [self._sources(job)[index] for index in indices]
            selected_names = [job.names[index] for index in indices]
            if job.status not in ("failed", "cancelled", "partial") or not all(
                path.is_file() for path in selected_sources
            ):
                raise ConversionError("Повтор недоступен. Добавьте исходные файлы заново.")
            if job.local_input:
                result = self.submit_local(
                    [self._local_records(identifier)[index] for index in indices],
                    selected_names,
                    job.target,
                    job.options,
                )
                self.update(result.id, retry_of=identifier)
                result.retry_of = identifier
                return result
            fresh = self.reserve()
            sources = []
            try:
                for index, original in enumerate(selected_sources):
                    destination = (
                        self.root / fresh / "input" / f"{index:03d}{Path(selected_names[index]).suffix}"
                    )
                    shutil.copyfile(original, destination)
                    sources.append(destination)
                result = self.submit(fresh, sources, selected_names, job.target, job.options)
                self.update(fresh, retry_of=identifier)
                result.retry_of = identifier
                return result
            except BaseException:
                shutil.rmtree(self.root / fresh, ignore_errors=True)
                raise

    def cancel(self, identifier):
        with self.lock:
            job = self.jobs[identifier]
            if job.status == "cancelled":
                return self._snapshot(job)
            if job.status not in ("queued", "running", "cancelling"):
                raise ConversionError("Задание уже завершено.")
            self._events[identifier].set()
            future = self._futures.get(identifier)
            if future and future.cancel():
                self._finish_cancel(identifier)
            else:
                self.update(identifier, status="cancelling", message="Останавливаем обработку…")
            return self.get(identifier)

    def _finish_cancel(self, identifier):
        folder = self.root / identifier
        shutil.rmtree(folder / "work", ignore_errors=True)
        shutil.rmtree(folder / "output", ignore_errors=True)
        (folder / "results.zip").unlink(missing_ok=True)
        self.update(
            identifier,
            status="cancelled",
            phase="cancelled",
            message="Отменено",
            outputs=[],
            output_size=0,
            error=None,
            error_action=None,
            progress_indeterminate=False,
            finished_at=time.time(),
            retry_available=self._retain_retry(identifier),
            input_progress=finish_inputs(self.get(identifier), "cancelled"),
        )

    def close(self) -> None:
        self.executor.shutdown(wait=True)
