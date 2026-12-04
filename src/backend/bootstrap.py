"""Composition root. Concrete dependencies are assembled outside application services."""

from domain.presets import Preset as Preset
from domain.presets import PresetInput as PresetInput
from infrastructure import config, previews
from infrastructure.editors import images, scans
from infrastructure.engines import archive_contents, capabilities
from infrastructure.engines.converters import data, pdf, sqlite_tables
from infrastructure.files import inspection, local_files
from infrastructure.processes import conversion, execution
from infrastructure.processes.job_scheduler import JobScheduler
from infrastructure.runtime import FileSystem, SystemClock, new_id
from infrastructure.storage.job_downloads import JobDownloads
from infrastructure.storage.job_history import JobHistory
from infrastructure.storage.presets import JsonPresetRepository
from infrastructure.storage.temporary_files import TemporaryFiles, cleanup_workspaces
from services.application import ApplicationServices
from services.archives import ArchiveService
from services.capabilities import CatalogService
from services.editors import EditorService
from services.input_progress import InputTracker as ServiceInputTracker
from services.inspection import InspectionService
from services.job_execution import JobExecution as ServiceJobExecution
from services.job_preparation import PreparationService
from services.jobs import JobStore as ServiceJobStore
from services.local_inputs import LocalInputsService
from services.presets import PresetService
from services.previews import PreviewService


def create_preparation(*, capability_provider=None, max_files=None):
    provider = capability_provider if capability_provider is not None else lambda: capabilities.capabilities()
    return PreparationService(provider, max_files=config.MAX_FILES if max_files is None else max_files)


class PresetStore(PresetService):
    """Root-only constructor preserving the legacy storage-directory API."""

    def __init__(self, storage):
        super().__init__(JsonPresetRepository(storage), new_id)

    @property
    def path(self):
        return self.repository.path

    @property
    def lock(self):
        return self.repository.lock

    def _write(self, values):
        return self.repository.write(values)


class FileInspector:
    supported_inputs = inspection.SUPPORTED_INPUTS
    detect_extension = staticmethod(inspection.detect_extension)
    source_extension = staticmethod(inspection.source_extension)
    sheet_names = staticmethod(data.sheet_names)
    database_tables = staticmethod(sqlite_tables.inspect)


def build_inspection():
    return InspectionService(FileInspector())


def build_features(storage=None):
    preparation = create_preparation()
    return ApplicationServices(
        inspection=build_inspection(),
        preparation=preparation,
        local_inputs=LocalInputsService(local_files, preparation),
        editors=EditorService(images, scans, max_file_bytes=config.MAX_FILE_BYTES),
        archives=ArchiveService(archive_contents),
        previews=PreviewService(previews),
        presets=PresetStore(config.STORAGE_DIR if storage is None else storage),
        catalog=CatalogService(lambda: capabilities.capabilities()),
    )


class InputTracker(ServiceInputTracker):
    def __init__(self, store, identifier):
        super().__init__(store, identifier, clock=SystemClock())


class JobExecution(ServiceJobExecution):
    """Compatibility constructor; all pipeline behavior lives in the service base."""

    def __init__(self, repository, event_for, completion_handler, *, features=None, files=None, clock=None):
        features = build_features() if features is None else features
        super().__init__(
            repository,
            event_for,
            completion_handler,
            files=FileSystem() if files is None else files,
            clock=SystemClock() if clock is None else clock,
            engine=conversion,
            cancellation=execution,
            merger=pdf,
            local_inputs=features.local_inputs,
        )


class JobStore(ServiceJobStore):
    """Root-only wiring, preserving JobStore(root) for old web/desktop callers."""

    def __init__(self, root):
        features = build_features()
        files, clock = FileSystem(), SystemClock()
        history = JobHistory(root)
        downloads = JobDownloads(history)
        scheduler = JobScheduler(history, self._process, self._finish_cancel)
        pipeline = JobExecution(
            history,
            lambda identifier: scheduler.events[identifier],
            lambda: self.on_completed,
            features=features,
            files=files,
            clock=clock,
        )
        temporary = TemporaryFiles(root.parent, self._protected_temporary_paths, history.lock)
        super().__init__(
            history=history,
            downloads=downloads,
            scheduler=scheduler,
            execution=pipeline,
            temporary=temporary,
            files=files,
            clock=clock,
            local_inputs=features.local_inputs,
            cleanup_workspaces=cleanup_workspaces,
            temporary_root=config.STORAGE_DIR / "temporary",
            features=features,
        )
        history.is_pinned = downloads.is_pinned
        history.on_deleted = self._forget
        history._load_history()
        temporary.cleanup()
        cleanup_workspaces(config.STORAGE_DIR / "temporary")
