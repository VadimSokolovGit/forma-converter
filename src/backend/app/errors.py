"""Legacy request errors; domain exceptions carry no HTTP status."""

from domain.errors import ConversionError as ConversionError
from domain.errors import RuleError
from services.errors import PreparationError as ServicePreparationError
from services.errors import RejectionReason


class PreparationError(ConversionError):
    """Request rejection shared by adapters; status preserves the existing API."""

    def __init__(self, message: str, status_code: int = 400, *, code=None, parameters=None):
        super().__init__(message, code=code, parameters=parameters)
        self.status_code = status_code


def preparation_from_rule(error: RuleError) -> PreparationError:
    status = 429 if error.code == "compression_total_minimum" else 400
    return PreparationError(str(error), status, code=error.code, parameters=error.parameters)


def preparation_from_service(error: ServicePreparationError) -> PreparationError:
    status = {RejectionReason.INVALID: 400, RejectionReason.RESOURCE_LIMIT: 429,
              RejectionReason.ENGINE_MISSING: 503}[error.reason]
    return PreparationError(str(error), status, code=error.code, parameters=error.parameters)
