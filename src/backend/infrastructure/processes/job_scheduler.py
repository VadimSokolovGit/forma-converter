"""Owns execution slots, futures and cancellation events."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from domain.errors import ConversionError
from domain.job_status import ACTIVE
from services.ports import JobRepository, TaskExecutor

from infrastructure.config import MAX_JOBS


class JobScheduler:
    def __init__(
        self, repository: JobRepository, process, finish_cancel, *, executor: TaskExecutor | None = None,
    ):
        self.repository = repository
        self.process = process
        self.finish_cancel = finish_cancel
        self.executor = executor
        if self.executor is None:
            self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="converter")
        self.events = {}
        self.futures = {}
        self.closed = False

    def reserve(self):
        repo = self.repository
        with repo.lock:
            if self.closed:
                raise ConversionError(
                    "Очередь завершает работу. Запустите приложение заново.", code="queue_closing"
                )
            active = sum(job.status in ACTIVE for job in repo.jobs.values())
            uploading = sum(1 for path in repo.root.iterdir() if path.is_dir() and path.name not in repo.jobs)
            if active + uploading >= MAX_JOBS:
                raise ConversionError(
                    "Очередь заполнена. Дождитесь завершения текущих заданий.", code="queue_full"
                )
            identifier = uuid.uuid4().hex
            (repo.root / identifier / "input").mkdir(parents=True)
            return identifier

    def enqueue(self, job, sources, names, target, options):
        repo = self.repository
        with repo.lock:
            if self.closed:
                raise ConversionError(
                    "Очередь завершает работу. Запустите приложение заново.", code="queue_closing"
                )
            try:
                repo.jobs[job.id] = job
                repo._save(job)
                self.events[job.id] = threading.Event()
                self.futures[job.id] = self.executor.submit(
                    self.process, job.id, sources, names, target, options
                )
            except BaseException:
                repo.jobs.pop(job.id, None)
                self.forget(job.id)
                raise
            return job.model_copy(deep=True)

    def cancel(self, identifier):
        repo = self.repository
        with repo.lock:
            job = repo.jobs[identifier]
            if job.status == "cancelled":
                return repo.get(identifier)
            if job.status not in ACTIVE:
                raise ConversionError("Задание уже завершено.", code="job_already_finished")
            self.events[identifier].set()
            future = self.futures.get(identifier)
            if future and future.cancel():
                self.finish_cancel(identifier)
            else:
                repo.update(
                    identifier,
                    status="cancelling",
                    message="Останавливаем обработку…",
                    message_info={"code": "job_cancelling", "parameters": {}},
                )
            return repo.get(identifier)

    def forget(self, identifier):
        self.events.pop(identifier, None)
        self.futures.pop(identifier, None)

    def close(self):
        with self.repository.lock:
            self.closed = True
        self.executor.shutdown(wait=True)
