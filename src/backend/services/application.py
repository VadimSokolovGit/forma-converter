"""Application scenarios assembled externally, with no creation side effects."""

from dataclasses import dataclass

from services.archives import ArchiveService
from services.capabilities import CatalogService
from services.editors import EditorService
from services.inspection import InspectionService
from services.job_preparation import PreparationService
from services.local_inputs import LocalInputsService
from services.presets import PresetService
from services.previews import PreviewService


@dataclass(frozen=True)
class ApplicationServices:
    inspection: InspectionService
    preparation: PreparationService
    local_inputs: LocalInputsService
    editors: EditorService
    archives: ArchiveService
    previews: PreviewService
    presets: PresetService
    catalog: CatalogService
