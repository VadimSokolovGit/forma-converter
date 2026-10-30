"""HTTP routes: archives."""

from pathlib import Path

from fastapi import APIRouter, File, UploadFile

from app import config
from app.api.errors import ApplicationHTTPError
from app.errors import ConversionError

router = APIRouter()


@router.post("/api/archive/contents")
def archive_contents(file: UploadFile = File(...)):
    from app.archive_contents import inspect

    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Архив должен быть непустым и не больше 100 МБ.", code="archive_upload_limit"
            )
        name = Path(file.filename or "archive.zip")
        return inspect(file.file, name.suffix[1:].lower(), name.stem)
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()
