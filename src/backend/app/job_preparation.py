"""Legacy request adapter: services reject by reason, HTTP compatibility stays here."""

from bootstrap import create_preparation
from services.errors import PreparationError as ServicePreparationError
from services.ports import CapabilityProvider

from app.config import MAX_FILES
from app.dependencies import capabilities
from app.errors import preparation_from_service
from app.models import Options


def validate_formats(names: list[str], target: str, options: Options, *, check_engines=True,
                     capability_provider: CapabilityProvider | None = None) -> None:
    provider = capability_provider if capability_provider is not None else lambda: capabilities()
    try:
        return create_preparation(capability_provider=provider, max_files=MAX_FILES).validate_formats(
            names, target, options, check_engines=check_engines,
        )
    except ServicePreparationError as error:
        raise preparation_from_service(error) from error


def prepare_job(names: list[str], target: str, settings: Options | dict) -> Options:
    try:
        service = create_preparation(capability_provider=lambda: capabilities(), max_files=MAX_FILES)
        return service.prepare_job(
            names, target, settings,
        )
    except ServicePreparationError as error:
        raise preparation_from_service(error) from error
