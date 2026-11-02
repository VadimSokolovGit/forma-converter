"""Shared HTTP translation of expected application errors."""

from contextlib import contextmanager

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.errors import ConversionError, PreparationError


class ApplicationHTTPError(HTTPException):
    def __init__(self, status_code, error, *, code=None, parameters=None):
        if code:
            error = ConversionError(str(error), code=code, parameters=parameters)
        super().__init__(status_code, str(error))
        self.error_info = getattr(error, "error_info", None)


async def application_error(request: Request, exc: ApplicationHTTPError):
    body = {"detail": exc.detail}
    if exc.error_info is not None:
        body["error_info"] = exc.error_info
    return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)


async def preparation_error(request: Request, exc: PreparationError):
    return await application_error(request, ApplicationHTTPError(exc.status_code, exc))


@contextmanager
def api_errors(status_code, exceptions=(ConversionError,)):
    try:
        yield
    except exceptions as exc:
        raise ApplicationHTTPError(status_code, exc) from exc
