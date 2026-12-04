class ConversionError(Exception):
    """Ожидаемая ошибка с сообщением, которое можно показать пользователю."""

    def __init__(self, *args, code: str | None = None, parameters: dict | None = None):
        super().__init__(*args)
        self.code = code
        self.parameters = dict(parameters or {})

    @property
    def error_info(self) -> dict | None:
        """Additive transport metadata; legacy str/args remain unchanged."""
        if self.code is None:
            return None
        return {"code": self.code, "parameters": dict(self.parameters)}


class RuleError(ConversionError):
    """Invalid user intent; transport adapters choose the response status."""


class Cancelled(ConversionError):
    """Cancellation won the race with publishing results."""
