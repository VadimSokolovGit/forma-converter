"""HTTP routes: jobs."""

import shutil
from pathlib import Path

from domain.models import Options
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from infrastructure import config
from pydantic import ValidationError

from api.dependencies import find_job, job_store, upload_name
from api.errors import ApplicationHTTPError, api_errors
from app.errors import ConversionError, PreparationError
from app.filenames import safe_name
from app.job_preparation import prepare_job

router = APIRouter()


@router.get("/api/jobs")
def list_jobs(request: Request):
    return job_store(request).list_jobs()


@router.post("/api/jobs", status_code=202)
async def create_job(
    request: Request, files: list[UploadFile] = File(...), target: str = Form(...), options: str = Form("{}")
):
    store = job_store(request)
    identifier = None
    try:
        try:
            settings = Options.model_validate_json(options)
        except ValidationError as exc:
            raise ApplicationHTTPError(
                422, "Некорректные настройки конвертации.", code="conversion_settings_invalid"
            ) from exc
        if not 1 <= len(files) <= config.MAX_FILES:
            raise PreparationError(
                "Можно загрузить от 1 до 20 файлов.",
                code="file_count",
                parameters={"maximum": config.MAX_FILES},
            )
        names = [
            safe_name(file.filename or "")
            if settings.operation != "convert"
            else upload_name(file, request.app.state.features.inspection)[0]
            for file in files
        ]
        settings = prepare_job(names, target, settings)
        identifier = store.reserve()
        sources = []
        total = 0
        for index, (upload, name) in enumerate(zip(files, names, strict=True)):
            source = store.root / identifier / "input" / f"{index:03d}{Path(name).suffix}"
            size = 0
            with source.open("wb") as handle:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    total += len(chunk)
                    if size > config.MAX_FILE_BYTES or total > config.MAX_REQUEST_BYTES:
                        raise ApplicationHTTPError(
                            413, "Лимит: 100 МБ на файл и 500 МБ на загрузку.", code="batch_upload_limit"
                        )
                    handle.write(chunk)
            if not size:
                raise ApplicationHTTPError(
                    400, f"Файл «{name}» пуст.", code="filename_empty", parameters={"name": name}
                )
            sources.append(source)
        return store.submit(identifier, sources, names, target, settings)
    except PreparationError as exc:
        raise ApplicationHTTPError(exc.status_code, exc) from exc
    except ConversionError as exc:
        if identifier:
            shutil.rmtree(store.root / identifier, ignore_errors=True)
        raise ApplicationHTTPError(429, exc) from exc
    except HTTPException:
        if identifier:
            shutil.rmtree(store.root / identifier, ignore_errors=True)
        raise
    except BaseException:
        if identifier:
            shutil.rmtree(store.root / identifier, ignore_errors=True)
        raise
    finally:
        for upload in files:
            await upload.close()


@router.get("/api/jobs/{identifier}")
def get_job(request: Request, identifier: str):
    return find_job(request, identifier)


@router.post("/api/jobs/{identifier}/cancel")
def cancel_job(request: Request, identifier: str):
    find_job(request, identifier)
    with api_errors(409):
        return job_store(request).cancel(identifier)


@router.post("/api/jobs/{identifier}/retry", status_code=202)
def retry_job(request: Request, identifier: str):
    find_job(request, identifier)
    with api_errors(409):
        return job_store(request).retry(identifier)


@router.delete("/api/jobs/{identifier}")
def delete_job(request: Request, identifier: str):
    find_job(request, identifier)
    with api_errors(409):
        job_store(request).delete(identifier)
    return {"deleted": True}
