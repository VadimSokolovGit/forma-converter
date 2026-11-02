"""HTTP routes: archives."""

from pathlib import Path

from domain.errors import ConversionError
from fastapi import APIRouter, File, Request, UploadFile
from infrastructure import config

from api.errors import ApplicationHTTPError

router = APIRouter()


@router.post("/api/archive/contents")
def archive_contents(request: Request, file: UploadFile = File(...)):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Архив должен быть непустым и не больше 100 МБ.", code="archive_upload_limit"
            )
        name = Path(file.filename or "archive.zip")
        return request.app.state.features.archives.inspect(file.file, name.suffix[1:].lower(), name.stem)
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()
