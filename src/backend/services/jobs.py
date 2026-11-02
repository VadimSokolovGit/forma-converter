"""Job creation, retry and lifecycle, independent of concrete storage and engines."""

from collections.abc import Callable
from pathlib import Path

from domain.errors import ConversionError
from domain.input_files import InputFile, legacy_options
from domain.models import InputProgress, Job, Options

from services.application import ApplicationServices
from services.local_inputs import LocalInputsService
from services.ports import Clock, Downloads, FileSystem, JobPipeline, JobRepository, Scheduler, TemporaryFiles


class JobStore:
    def __init__(
        self,
        *,
        history: JobRepository,
        downloads: Downloads,
        scheduler: Scheduler,
        execution: JobPipeline,
        temporary: TemporaryFiles,
        files: FileSystem,
        clock: Clock,
        local_inputs: LocalInputsService,
        cleanup_workspaces: Callable[[Path], None],
        temporary_root: Path,
        features: ApplicationServices,
    ):
        self.history, self.downloads, self.scheduler = history, downloads, scheduler
        self.execution, self.temporary = execution, temporary
        self.files, self.clock, self.local_inputs = files, clock, local_inputs
        self.cleanup_workspaces, self.temporary_root = cleanup_workspaces, temporary_root
        self.features = features
        self.on_completed = None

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
            created_at=self.clock.time(),
            message_info={"code": "job_queued", "parameters": {}},
            options=options,
            local_input=local_input,
            inputs=inputs or [],
            input_size=sum(self.files.size(path) for path in sources),
            input_progress=[
                InputProgress(
                    index=index,
                    input_size=self.files.size(path),
                    message_info={"code": "input_queued", "parameters": {}},
                )
                for index, path in enumerate(sources)
            ],
        )
        return self.scheduler.enqueue(job, sources, names, target, options)

    def submit_local(self, records, names, target, options, *, inputs=None):
        self.local_inputs.check_admission(records, names, target, options, self.root)
        identifier = self.reserve()
        try:
            self.files.write_json(self.root / identifier / "local-inputs.json", records)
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
            self.files.remove_tree(self.root / identifier, ignore_errors=True)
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
                self.files.is_file(path) for path in selected_sources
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
                    self.files.copy(original, destination)
                    sources.append(destination)
                result = self.submit(
                    fresh, sources, selected_names, job.target, options, inputs=selected_inputs
                )
                self.update(fresh, retry_of=identifier)
                result.retry_of = identifier
                return result
            except BaseException:
                self.files.remove_tree(self.root / fresh, ignore_errors=True)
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
                        paths.extend(self.files.glob(self.temporary.root, "*.png"))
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
        self.cleanup_workspaces(self.temporary_root)

    def acquire_download(self, identifier):
        return self.downloads.acquire_download(identifier)

    def release_download(self, identifier):
        return self.downloads.release_download(identifier)

    def archive(self, identifier):
        return self.downloads.archive(identifier)
