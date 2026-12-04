"""HTTP-only access to application services and uploaded filenames."""

from pathlib import Path

from domain.formats import SQLITE
from fastapi import Request, UploadFile

from api.errors import ApplicationHTTPError
from app.filenames import safe_name


def job_store(request: Request):
    return request.app.state.store


def preset_store(request: Request):
    return request.app.state.presets


def upload_name(upload: UploadFile, inspection=None) -> tuple[str, str | None]:
    if inspection is None:
        from bootstrap import build_inspection

        inspection = build_inspection()
    name = safe_name(upload.filename or "")
    if Path(name).suffix[1:] in SQLITE:
        if inspection.detect_extension(upload.file) != ("sqlite", "application/vnd.sqlite3"):
            raise ApplicationHTTPError(415, "Файл не является базой SQLite.", code="sqlite_invalid")
        return name, "application/vnd.sqlite3"
    if Path(name).suffix[1:] in inspection.supported_inputs:
        return name, None
    detected = inspection.detect_extension(upload.file)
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
