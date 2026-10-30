"""HTTP-only access to application services and uploaded filenames."""

from pathlib import Path

from fastapi import Request, UploadFile

from app.api.errors import ApplicationHTTPError
from app.filenames import safe_name
from app.inspection import SUPPORTED_INPUTS, detect_extension


def job_store(request: Request):
    return request.app.state.store


def preset_store(request: Request):
    return request.app.state.presets


def upload_name(upload: UploadFile) -> tuple[str, str | None]:
    name = safe_name(upload.filename or "")
    if Path(name).suffix[1:] in SUPPORTED_INPUTS:
        return name, None
    detected = detect_extension(upload.file)
    if not detected:
        raise ApplicationHTTPError(
            400,
            f"Не удалось определить формат файла «{name}». "
            "Добавьте правильное расширение, например .png, .pdf или .docx.",
            code="filename_format_unknown",
            parameters={"name": name},
        )
    extension, mime = detected
    return f"{name}.{extension}", mime


def find_job(request: Request, identifier: str):
    job = job_store(request).get(identifier)
    if not job:
        raise ApplicationHTTPError(
            404, "Задание не найдено. Возможно, истёк срок хранения (1 час).", code="job_not_found"
        )
    return job
