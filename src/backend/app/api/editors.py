"""HTTP routes: editors."""

from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import ValidationError

from app import config
from app.api.errors import ApplicationHTTPError
from app.errors import ConversionError

router = APIRouter()


@router.post("/api/editor/scan")
def scan_image(file: UploadFile = File(...), settings: str = Form("{}")):
    from app.scan_editor import ScanSettings, process

    try:
        options = ScanSettings.model_validate_json(settings)
        return process(file.file.read(config.MAX_FILE_BYTES + 1), options)
    except ValidationError as exc:
        raise ApplicationHTTPError(
            422, "Проверьте параметры обработки скана.", code="scan_settings_invalid"
        ) from exc
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()


@router.post("/api/editor/source")
def editor_source(file: UploadFile = File(...)):
    from app.image_editor import source

    try:
        content = file.file.read(config.MAX_FILE_BYTES + 1)
        return source(content, Path(file.filename or "").suffix[1:].lower())
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()
