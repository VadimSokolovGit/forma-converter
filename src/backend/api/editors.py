"""HTTP routes: editors."""

from pathlib import Path

from domain.errors import ConversionError
from fastapi import APIRouter, File, Form, Request, UploadFile
from infrastructure import config
from pydantic import ValidationError

from api.errors import ApplicationHTTPError

router = APIRouter()


@router.post("/api/editor/scan")
def scan_image(request: Request, file: UploadFile = File(...), settings: str = Form("{}")):
    from domain.scan_settings import ScanSettings

    try:
        options = ScanSettings.model_validate_json(settings)
        return request.app.state.features.editors.process_scan(
            file.file.read(config.MAX_FILE_BYTES + 1), options
        )
    except ValidationError as exc:
        raise ApplicationHTTPError(
            422, "Проверьте параметры обработки скана.", code="scan_settings_invalid"
        ) from exc
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()


@router.post("/api/editor/source")
def editor_source(request: Request, file: UploadFile = File(...)):
    try:
        content = file.file.read(config.MAX_FILE_BYTES + 1)
        return request.app.state.features.editors.source(
            content, Path(file.filename or "").suffix[1:].lower()
        )
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        file.file.close()
