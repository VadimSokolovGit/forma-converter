"""Public job facade: composes storage, scheduling, execution and downloads."""

import json
import shutil
import time
from pathlib import Path

from app import config
from app.errors import ConversionError
from app.input_files import InputFile, legacy_options
from app.job_downloads import JobDownloads
from app.job_execution import JobExecution
from app.job_history import JobHistory
from app.job_scheduler import JobScheduler
from app.local_files import check_admission
from app.models import InputProgress, Job, Options
from app.temporary_files import TemporaryFiles, cleanup_workspaces


class JobStore:
    def __init__(self, root: Path):
        self.on_completed = None
        self.history = JobHistory(root)
        self.downloads = JobDownloads(self.history)
        self.scheduler = JobScheduler(self.history, self._process, self._finish_cancel)
        self.execution = JobExecution(
            self.history, lambda identifier: self.scheduler.events[identifier], lambda: self.on_completed
        )
        self.history.is_pinned = self.downloads.is_pinned
        self.history.on_deleted = self._forget
        self.history._load_history()
        self.temporary = TemporaryFiles(root.parent, self._protected_temporary_paths, self.lock)
        self.temporary.cleanup()
        cleanup_workspaces(config.STORAGE_DIR / "temporary")

    @property
    def root(self):
        return self.history.root

    @property
    def lock(self):
        return self.history.lock

    @property
    def jobs(self):
        return self.history.jobs

    @property
    def _downloads(self):
        # Compatibility for existing diagnostics; ownership is in downloads.
        return self.downloads.pins

    def _forget(self, identifier):
        self.scheduler.forget(identifier)
        self.downloads.forget(identifier)

    def reserve(self):
        return self.scheduler.reserve()

    def _process(self, *args):
        return self.execution._process(*args)

    def _finish_cancel(self, identifier):
        return self.execution._finish_cancel(identifier)

    def submit(
        self,
        identifier: str,
        sources: list[Path],
        names: list[str],
        target: str,
        options: Options,
        *,
        local_input=False,
        inputs: list[InputFile] | None = None,
    ) -> Job:
        job = Job(
            id=identifier,
            target=target,
            names=names,
            created_at=time.time(),
            message_info={"code": "job_queued", "parameters": {}},
            options=options,
            local_input=local_input,
            inputs=inputs or [],
            input_size=sum(path.stat().st_size for path in sources),
            input_progress=[
                InputProgress(
                    index=index,
                    input_size=path.stat().st_size,
                    message_info={"code": "input_queued", "parameters": {}},
                )
                for index, path in enumerate(sources)
            ],
        )
        return self.scheduler.enqueue(job, sources, names, target, options)

    def submit_local(self, records, names, target, options, *, inputs=None):
        check_admission(records, names, target, options, self.root)
        identifier = self.reserve()
        try:
            (self.root / identifier / "local-inputs.json").write_text(
                json.dumps(records, ensure_ascii=False), encoding="utf-8"
            )
            return self.submit(
                identifier,
                [Path(item["path"]) for item in records],
                names,
                target,
                options,
                local_input=True,
                inputs=inputs,
            )
        except BaseException:
            shutil.rmtree(self.root / identifier, ignore_errors=True)
            raise

    def retry(self, identifier):
        with self.lock:
            job = self.jobs[identifier]
            if job.status not in ("failed", "cancelled", "partial"):
                raise ConversionError(
                    "Повтор недоступен. Добавьте исходные файлы заново.", code="retry_unavailable"
                )
            indices = (
                sorted({item.index for item in job.failures}) if job.failures else list(range(len(job.names)))
            )
            if not indices or any(not 0 <= index < len(job.names) for index in indices):
                raise ConversionError(
                    "Некорректный список файлов для повтора. Добавьте файлы заново.",
                    code="retry_files_invalid",
                )
            selected_inputs = [job.inputs[index].model_copy(deep=True) for index in indices]
            options = legacy_options(job.options, selected_inputs)
            selected_sources = [self._sources(job)[index] for index in indices]
            selected_names = [job.names[index] for index in indices]
            if job.status not in ("failed", "cancelled", "partial") or not all(
                path.is_file() for path in selected_sources
            ):
                raise ConversionError(
                    "Повтор недоступен. Добавьте исходные файлы заново.", code="retry_unavailable"
                )
            if job.local_input:
                result = self.submit_local(
                    [self._local_records(identifier)[index] for index in indices],
                    selected_names,
                    job.target,
                    options,
                    inputs=selected_inputs,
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
                result = self.submit(
                    fresh, sources, selected_names, job.target, options, inputs=selected_inputs
                )
                self.update(fresh, retry_of=identifier)
                result.retry_of = identifier
                return result
            except BaseException:
                shutil.rmtree(self.root / fresh, ignore_errors=True)
                raise

    def cancel(self, identifier):
        return self.scheduler.cancel(identifier)

    def close(self):
        self.scheduler.close()
        self.temporary.close()

    def _protected_temporary_paths(self):
        with self.lock:
            paths = []
            for job in self.jobs.values():
                if job.local_input:
                    try:
                        paths.extend(record["path"] for record in self._local_records(job.id))
                    except (OSError, ValueError, KeyError):
                        # An unreadable manifest must not cause deletion of its inputs.
                        paths.extend(self.temporary.root.glob("*.png"))
            return paths

    def _save(self, job):
        return self.history._save(job)

    def _sources(self, job):
        return self.history._sources(job)

    def _local_records(self, identifier):
        return self.history._local_records(identifier)

    def _retain_retry(self, identifier):
        return self.history._retain_retry(identifier)

    def get(self, identifier):
        return self.history.get(identifier)

    def delete(self, identifier):
        result = self.history.delete(identifier)
        self.temporary.cleanup()
        return result

    def file_path(self, identifier, output):
        return self.history.file_path(identifier, output)

    def update(self, identifier, **changes):
        return self.history.update(identifier, **changes)

    def list_jobs(self):
        return self.history.list_jobs()

    def cleanup(self):
        self.history.cleanup()
        self.temporary.cleanup()
        cleanup_workspaces(config.STORAGE_DIR / "temporary")

    def acquire_download(self, identifier):
        return self.downloads.acquire_download(identifier)

    def release_download(self, identifier):
        return self.downloads.release_download(identifier)

    def archive(self, identifier):
        return self.downloads.archive(identifier)
