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


class PreparationError(ConversionError):
    """Request rejection shared by adapters; status preserves the existing API."""

    def __init__(self, message: str, status_code: int = 400, *, code=None, parameters=None):
        super().__init__(message, code=code, parameters=parameters)
        self.status_code = status_code
