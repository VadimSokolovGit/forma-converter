"""Download response ownership and scoped preview pins."""

from contextlib import contextmanager

from fastapi.responses import FileResponse

from app.api.dependencies import job_store
from app.api.errors import ApplicationHTTPError
from app.errors import ConversionError


class ResultZipResponse(FileResponse):
    """Освобождает защиту архива и при оборванном скачивании."""

    def __init__(
        self, path, store, identifier, filename="Forma — результаты.zip", media_type="application/zip"
    ):
        super().__init__(path, filename=filename, media_type=media_type)
        self.store, self.identifier = store, identifier

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.store.release_download(self.identifier)


@contextmanager
def pinned_preview(request, identifier):
    store = job_store(request)
    try:
        store.acquire_download(identifier)
    except ConversionError as exc:
        raise ApplicationHTTPError(410, exc) from exc
    try:
        yield store
    finally:
        store.release_download(identifier)
