"""HTTP routes: files."""

from pathlib import Path

from domain.errors import ConversionError
from domain.formats import IMAGES
from fastapi import APIRouter, Query, Request

from api.dependencies import find_job, job_store
from api.errors import ApplicationHTTPError
from api.responses import ResultZipResponse, pinned_preview

router = APIRouter()


@router.get("/api/jobs/{identifier}/download")
def download_zip(request: Request, identifier: str):
    job = find_job(request, identifier)
    if job.status not in ("done", "partial"):
        raise ApplicationHTTPError(409, "Результат ещё не готов.", code="result_not_ready")
    store = job_store(request)
    try:
        path = store.archive(identifier)
    except ConversionError as exc:
        raise ApplicationHTTPError(409, exc) from exc
    except OSError as exc:
        raise ApplicationHTTPError(
            507, "Не удалось подготовить ZIP. Проверьте свободное место.", code="zip_prepare_failed"
        ) from exc
    return ResultZipResponse(path, store, identifier)


@router.get("/api/jobs/{identifier}/files/{file_id}")
def download_file(request: Request, identifier: str, file_id: str):
    job = find_job(request, identifier)
    output = next((item for item in job.outputs if item.id == file_id), None)
    if job.status not in ("done", "partial") or not output:
        raise ApplicationHTTPError(404, "Результат не найден.", code="result_not_found")
    store = job_store(request)
    try:
        store.acquire_download(identifier)
    except ConversionError as exc:
        raise ApplicationHTTPError(410, exc) from exc
    try:
        return ResultZipResponse(
            store.file_path(identifier, output), store, identifier, filename=output.name, media_type=None
        )
    except BaseException:
        store.release_download(identifier)
        raise


@router.get("/api/jobs/{identifier}/files/{file_id}/preview")
def preview_result(
    request: Request,
    identifier: str,
    file_id: str,
    page: int | None = Query(None, ge=0),
    zoom: int = Query(1, ge=1, le=3),
):
    job = find_job(request, identifier)
    output = next((item for item in job.outputs if item.id == file_id), None)
    if job.status not in ("done", "partial") or not output:
        raise ApplicationHTTPError(404, "Результат не найден.", code="result_not_found")
    if Path(output.name).suffix[1:] not in (*IMAGES, "pdf"):
        raise ApplicationHTTPError(415, "Предпросмотр доступен для изображений и PDF.", code="preview_types")
    try:
        with pinned_preview(request, identifier) as store:
            return request.app.state.features.previews.from_path(
                store.file_path(identifier, output), page, zoom
            )
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc


@router.get("/api/jobs/{identifier}/inputs/{index}/preview")
def preview_original(
    request: Request,
    identifier: str,
    index: int,
    page: int = Query(0, ge=0),
    zoom: int = Query(1, ge=1, le=3),
):
    job = find_job(request, identifier)
    if job.status not in ("done", "partial") or not 0 <= index < len(job.names):
        raise ApplicationHTTPError(404, "Оригинал для сравнения не найден.", code="original_not_found")
    if Path(job.names[index]).suffix.lower()[1:] not in (*IMAGES, "pdf"):
        raise ApplicationHTTPError(415, "Сравнение доступно для изображений и PDF.", code="comparison_types")
    store = job_store(request)
    try:
        with pinned_preview(request, identifier):
            if job.local_input:
                request.app.state.features.local_inputs.validate_originals(
                    [store._local_records(identifier)[index]]
                )
            source = store._sources(job)[index]
            if not source.is_file():
                raise ApplicationHTTPError(
                    410,
                    "Копия оригинала уже очищена. Добавьте файл заново для предпросмотра.",
                    code="original_cleaned",
                )
            return request.app.state.features.previews.from_path(source, page, zoom)
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    except OSError as exc:
        raise ApplicationHTTPError(
            410,
            "Оригинал больше недоступен. Результат можно просмотреть отдельно.",
            code="original_unavailable",
        ) from exc
