"""Application rejection reasons; transport adapters choose response status codes."""

from enum import Enum

from domain.errors import ConversionError


class RejectionReason(str, Enum):
    INVALID = "invalid"
    RESOURCE_LIMIT = "resource_limit"
    ENGINE_MISSING = "engine_missing"


class PreparationError(ConversionError):
    def __init__(self, message: str, *, reason=RejectionReason.INVALID, code=None, parameters=None):
        super().__init__(message, code=code, parameters=parameters)
        self.reason = reason
