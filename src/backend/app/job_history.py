"""Repository owns job snapshots, their lock, manifests and retention policy."""

import json
import logging
import re
import shutil
import threading
import time
from pathlib import Path

from app.config import MAX_RETRY_BYTES, RESULT_TTL_SECONDS
from app.errors import ConversionError
from app.input_progress import finish_inputs
from app.job_status import JobStatus, validate_transition
from app.local_files import validate_originals
from app.models import Job, OutputFile

logger = logging.getLogger(__name__)


class JobHistory:
    def __init__(self, root: Path, *, is_pinned=lambda identifier: False, on_deleted=None):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs: dict[str, Job] = {}
        self.is_pinned = is_pinned
        self.on_deleted = on_deleted

    def _snapshot(self, job):
        result = job.model_copy(deep=True)
        if job.status == "queued":
            queue = sorted(
                (j for j in self.jobs.values() if j.status == "queued"), key=lambda j: j.created_at
            )
            result.queue_position = next(i + 1 for i, item in enumerate(queue) if item.id == job.id)
        return result

    def _load_history(self):
        for manifest in self.root.glob("*/job.json"):
            try:
                job = Job.model_validate_json(manifest.read_text(encoding="utf-8"))
                if manifest.parent.name != job.id:
                    continue
                if job.status in ("queued", "running", "cancelling"):
                    job.status = JobStatus.FAILED
                    job.error = "Приложение было закрыто во время обработки."
                    job.error_info = {"code": "job_interrupted", "parameters": {}}
                    job.message_info = None
                    job.error_action = (
                        "Нажмите «Повторить», если исходники ещё доступны, или загрузите файлы заново."
                    )
                    job.error_action_info = {"code": "advice_interrupted", "parameters": {}}
                    job.finished_at = time.time()
                    job.phase = "failed"
                    shutil.rmtree(manifest.parent / "work", ignore_errors=True)
                    shutil.rmtree(manifest.parent / "output", ignore_errors=True)
                    (manifest.parent / "results.zip").unlink(missing_ok=True)
                    job.outputs = []
                if job.status in ("done", "partial", "failed", "cancelled"):
                    job.input_progress = finish_inputs(job)
                job.retry_available = (
                    job.status in ("failed", "cancelled", "partial")
                    and bool(job.names)
                    and all(path.is_file() for path in self._sources(job))
                )
                if job.retry_available and job.local_input:
                    try:
                        validate_originals(self._local_records(job.id))
                    except ConversionError:
                        job.retry_available = False
                self.jobs[job.id] = job
                self._save(job)
            except (ValueError, OSError, KeyError, TypeError):
                logger.warning("Cannot read job manifest: %s", manifest)
        # До начала приёма запросов убираем незавершённые загрузки прошлого запуска.
        for folder in self.root.iterdir():
            if (
                folder.is_dir()
                and re.fullmatch(r"[a-f0-9]{32}", folder.name)
                and folder.name not in self.jobs
            ):
                shutil.rmtree(folder, ignore_errors=True)
        self.cleanup()
        retained = next((j.id for j in self.jobs.values() if j.retry_available or j.input_retained), None)
        if retained:
            self._retain_retry(retained)

    def _save(self, job: Job) -> None:
        path = self.root / job.id / "job.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(job.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(path)

    def _sources(self, job):
        if job.local_input:
            return [Path(record["path"]) for record in self._local_records(job.id)]
        return [
            self.root / job.id / "input" / f"{index:03d}{Path(name).suffix}"
            for index, name in enumerate(job.names)
        ]

    def _local_records(self, identifier):
        return json.loads((self.root / identifier / "local-inputs.json").read_text(encoding="utf-8"))

    def _retain_retry(self, identifier):
        with self.lock:
            candidates = [
                job
                for job in self.jobs.values()
                if job.id == identifier or job.status in ("failed", "cancelled") or job.input_retained
            ]
            candidates = [job for job in candidates if (self.root / job.id / "input").exists()]
            candidates = [job for job in candidates if not job.local_input]
            total = sum(job.input_size for job in candidates)
            for job in sorted(candidates, key=lambda j: j.created_at):
                if total <= MAX_RETRY_BYTES:
                    break
                if self.is_pinned(job.id):
                    continue
                shutil.rmtree(self.root / job.id / "input", ignore_errors=True)
                total -= job.input_size
                job.retry_available = False
                job.input_retained = False
                self._save(job)
            job = self.jobs[identifier]
            if job.local_input:
                try:
                    validate_originals(self._local_records(identifier))
                    return True
                except (OSError, ConversionError):
                    return False
            return bool(job.names) and all(path.is_file() for path in self._sources(job))

    def update(self, identifier: str, **changes) -> None:
        with self.lock:
            job = self.jobs[identifier]
            if "warnings" in changes and "warning_details" not in changes:
                changes["warning_details"] = []
            # A legacy caller's new text must never retain an earlier message's identity.
            for field in ("message", "error", "error_action"):
                if field in changes and field + "_info" not in changes:
                    changes[field + "_info"] = None
            if "status" in changes:
                changes["status"] = validate_transition(job.status, changes["status"])
            for key, value in changes.items():
                setattr(job, key, value)
            self._save(job)

    def get(self, identifier: str) -> Job | None:
        with self.lock:
            job = self.jobs.get(identifier)
            return self._snapshot(job) if job else None

    def list_jobs(self) -> list[Job]:
        with self.lock:
            return [
                self._snapshot(j)
                for j in sorted(self.jobs.values(), key=lambda j: j.created_at, reverse=True)
            ][:30]

    def delete(self, identifier: str) -> bool:
        with self.lock:
            job = self.jobs.get(identifier)
            if not job:
                return False
            if job.status in ("queued", "running", "cancelling"):
                raise ConversionError("Дождитесь завершения задания перед удалением.", code="delete_wait_job")
            if self.is_pinned(identifier):
                raise ConversionError(
                    "Дождитесь завершения скачивания перед удалением.", code="delete_wait_download"
                )
            shutil.rmtree(self.root / identifier)
            del self.jobs[identifier]
            if self.on_deleted:
                self.on_deleted(identifier)
            return True

    def cleanup(self) -> None:
        with self.lock:
            for job in list(self.jobs.values()):
                if (
                    job.status not in ("queued", "running", "cancelling")
                    and not self.is_pinned(job.id)
                    and time.time() - (job.finished_at or job.created_at) > RESULT_TTL_SECONDS
                ):
                    self.delete(job.id)

    def file_path(self, identifier: str, output: OutputFile) -> Path:
        return self.root / identifier / "output" / f"{output.id}{Path(output.name).suffix}"
