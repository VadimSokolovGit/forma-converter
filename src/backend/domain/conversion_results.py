"""Batch outputs and structured conversion failure shared across adapters."""

from domain.errors import ConversionError


class WorkerError(ConversionError):
    def __init__(self, failure):
        info = failure.get("message_info") or {}
        super().__init__(failure["message"], code=info.get("code"), parameters=info.get("parameters"))
        self.failure = failure


class BatchResult(list):
    def __init__(self, paths=(), failures=()):
        super().__init__(paths)
        self.failures = list(failures)


