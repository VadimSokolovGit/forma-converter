"""HTTP-слой. За конвертацию отвечает JobStore, за форматы — formats.py."""

import asyncio
import os
import re
import shutil
import sys
from contextlib import asynccontextmanager, contextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config, preview
from app.dependencies import capabilities
from app.errors import ConversionError
from app.formats import IMAGES, catalog, engine_for
from app.inspection import SUPPORTED_INPUTS, detect_extension
from app.jobs import JobStore
from app.models import Options
from app.presets import PresetInput, PresetStore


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


def safe_name(value: str) -> str:
    name = re.split(r"[/\\]", value)[-1]
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name).strip(" .")
    stem, suffix = Path(name).stem[:100], Path(name).suffix.lower()
    if not stem or len(suffix) > 12:
        raise HTTPException(400, "Некорректное имя файла.")
    if stem.split(".")[0].upper() in {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *[f"COM{i}" for i in range(1, 10)],
        *[f"LPT{i}" for i in range(1, 10)],
    }:
        stem = "_" + stem
    return stem + suffix


def upload_name(upload: UploadFile) -> tuple[str, str | None]:
    name = safe_name(upload.filename or "")
    if Path(name).suffix[1:] in SUPPORTED_INPUTS:
        return name, None
    detected = detect_extension(upload.file)
    if not detected:
        raise HTTPException(
            400,
            f"Не удалось определить формат файла «{name}». "
            "Добавьте правильное расширение, например .png, .pdf или .docx.",
        )
    extension, mime = detected
    return f"{name}.{extension}", mime


async def cleanup_loop(store: JobStore):
    while True:
        await asyncio.sleep(300)
        await asyncio.to_thread(store.cleanup)


@asynccontextmanager
async def lifespan(application: FastAPI):
    store = JobStore(config.DATA_DIR)
    application.state.store = store
    application.state.presets = PresetStore(config.STORAGE_DIR)
    cleaner = asyncio.create_task(cleanup_loop(store))
    yield
    cleaner.cancel()
    with suppress(asyncio.CancelledError):
        await cleaner
    await asyncio.to_thread(store.close)


app = FastAPI(title="Forma API", version="1.2.19", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])


@app.middleware("http")
async def local_requests(request: Request, call_next):
    if request.method in ("POST", "DELETE", "PUT", "PATCH"):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse(
                {"detail": "Запрос разрешён только из локального интерфейса."}, status_code=403
            )
        if request.method == "POST":
            try:
                size = int(request.headers.get("content-length", "-1"))
            except ValueError:
                return JSONResponse({"detail": "Некорректный размер запроса."}, status_code=400)
            if size < 0:
                return JSONResponse({"detail": "Для загрузки требуется Content-Length."}, status_code=411)
            if size > config.MAX_REQUEST_BYTES:
                return JSONResponse({"detail": "Общий размер загрузки превышает 500 МБ."}, status_code=413)
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # WKWebView enforces CSP on pywebview's eval-based native bridge.
    # Keep browser and Windows policies strict; allow this only in the local Cocoa app.
    scripts = (
        "'self' 'unsafe-eval'"
        if sys.platform == "darwin" and os.environ.get("FORMA_DESKTOP") == "1"
        else "'self'"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
        f"script-src {scripts}; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"
    )
    return response


@app.get("/api/formats")
def formats():
    return catalog()


@app.get("/api/presets")
def list_presets(request: Request):
    try:
        return request.app.state.presets.list()
    except (ConversionError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/presets", status_code=201)
def save_preset(request: Request, preset: PresetInput):
    try:
        return request.app.state.presets.save(preset)
    except (ConversionError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.delete("/api/presets/{identifier}")
def delete_preset(request: Request, identifier: str):
    try:
        if not request.app.state.presets.delete(identifier):
            raise HTTPException(404, "Профиль уже удалён.")
        return {"deleted": True}
    except (ConversionError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/docs", include_in_schema=False)
def api_docs():
    return FileResponse(config.FRONTEND_DIR / "api.html")


@app.get("/api/jobs")
def list_jobs(request: Request):
    return request.app.state.store.list_jobs()


@app.post("/api/inspect")
async def inspect_file(file: UploadFile = File(...)):
    try:
        if not file.size:
            raise HTTPException(400, "Файл пуст.")
        if file.size > config.MAX_FILE_BYTES:
            raise HTTPException(413, "Лимит: 100 МБ на файл.")
        name, mime = upload_name(file)
        return {"name": name, "extension": Path(name).suffix[1:], "mime": mime}
    finally:
        await file.close()


@app.post("/api/jobs", status_code=202)
async def create_job(
    request: Request, files: list[UploadFile] = File(...), target: str = Form(...), options: str = Form("{}")
):
    store = request.app.state.store
    identifier = None
    try:
        try:
            settings = Options.model_validate_json(options)
        except ValidationError as exc:
            raise HTTPException(422, "Некорректные настройки конвертации.") from exc
        if not 1 <= len(files) <= config.MAX_FILES:
            raise HTTPException(400, "Можно загрузить от 1 до 20 файлов.")
        if not re.fullmatch(r"[a-z0-9]{2,5}", target):
            raise HTTPException(400, "Неизвестный выходной формат.")
        if settings.merge and target != "pdf":
            raise HTTPException(400, "Объединение доступно только для PDF.")
        names = [
            safe_name(file.filename or "") if settings.operation != "convert" else upload_name(file)[0]
            for file in files
        ]
        available = capabilities()
        for name in names:
            engine = engine_for(Path(name).suffix[1:], target)
            if settings.operation != "convert":
                from app.converters.compression import validate

                validate(Path(name).suffix[1:], target, settings)
                continue
            if not engine:
                raise HTTPException(400, f"Преобразование {Path(name).suffix} → {target} не поддерживается.")
            if not available[engine]["available"]:
                raise HTTPException(
                    503,
                    f"Не установлен движок {available[engine]['name']}. "
                    + available[engine].get("hint", "Установите зависимости."),
                )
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
                        raise HTTPException(413, "Лимит: 100 МБ на файл и 500 МБ на загрузку.")
                    handle.write(chunk)
            if not size:
                raise HTTPException(400, f"Файл «{name}» пуст.")
            sources.append(source)
        return store.submit(identifier, sources, names, target, settings)
    except ConversionError as exc:
        raise HTTPException(429, str(exc)) from exc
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


@app.post("/api/sheets")
async def workbook_sheets(file: UploadFile = File(...)):
    from app.converters.data import sheet_names

    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise HTTPException(413, "Для списка листов загрузите XLSX до 100 МБ.")
        if Path(upload_name(file)[0]).suffix != ".xlsx":
            raise HTTPException(415, "Выбор листов доступен для XLSX.")
        return {"sheets": await asyncio.to_thread(sheet_names, file.file)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            400, "Не удалось прочитать листы XLSX. Проверьте файл и отсутствие пароля."
        ) from exc
    finally:
        await file.close()


def find_job(request: Request, identifier: str):
    job = request.app.state.store.get(identifier)
    if not job:
        raise HTTPException(404, "Задание не найдено. Возможно, истёк срок хранения (1 час).")
    return job


@app.get("/api/jobs/{identifier}")
def get_job(request: Request, identifier: str):
    return find_job(request, identifier)


@app.post("/api/preview")
async def preview_upload(
    file: UploadFile = File(...), page: int | None = Query(None, ge=0), zoom: int = Query(1, ge=1, le=3)
):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise HTTPException(413, "Предпросмотр поддерживает файлы до 100 МБ.")
        extension = Path(upload_name(file)[0]).suffix[1:]
        if extension not in (*IMAGES, "pdf"):
            raise HTTPException(415, "Предпросмотр доступен для изображений и PDF.")
        file.file.seek(0)
        content = await file.read(config.MAX_FILE_BYTES + 1)
        return await asyncio.to_thread(preview.create, content, extension, page, zoom)
    except ConversionError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        await file.close()


@app.post("/api/jobs/{identifier}/cancel")
def cancel_job(request: Request, identifier: str):
    find_job(request, identifier)
    try:
        return request.app.state.store.cancel(identifier)
    except ConversionError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/jobs/{identifier}/retry", status_code=202)
def retry_job(request: Request, identifier: str):
    find_job(request, identifier)
    try:
        return request.app.state.store.retry(identifier)
    except ConversionError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.delete("/api/jobs/{identifier}")
def delete_job(request: Request, identifier: str):
    find_job(request, identifier)
    try:
        request.app.state.store.delete(identifier)
    except ConversionError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"deleted": True}


@app.get("/api/jobs/{identifier}/download")
def download_zip(request: Request, identifier: str):
    job = find_job(request, identifier)
    if job.status not in ("done", "partial"):
        raise HTTPException(409, "Результат ещё не готов.")
    store = request.app.state.store
    try:
        path = store.archive(identifier)
    except ConversionError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(507, "Не удалось подготовить ZIP. Проверьте свободное место.") from exc
    return ResultZipResponse(path, store, identifier)


@app.get("/api/jobs/{identifier}/files/{file_id}")
def download_file(request: Request, identifier: str, file_id: str):
    job = find_job(request, identifier)
    output = next((item for item in job.outputs if item.id == file_id), None)
    if job.status not in ("done", "partial") or not output:
        raise HTTPException(404, "Результат не найден.")
    store = request.app.state.store
    try:
        store.acquire_download(identifier)
    except ConversionError as exc:
        raise HTTPException(410, str(exc)) from exc
    try:
        return ResultZipResponse(
            store.file_path(identifier, output), store, identifier, filename=output.name, media_type=None
        )
    except BaseException:
        store.release_download(identifier)
        raise


@contextmanager
def pinned_preview(request, identifier):
    store = request.app.state.store
    try:
        store.acquire_download(identifier)
    except ConversionError as exc:
        raise HTTPException(410, str(exc)) from exc
    try:
        yield store
    finally:
        store.release_download(identifier)


@app.get("/api/jobs/{identifier}/files/{file_id}/preview")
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
        raise HTTPException(404, "Результат не найден.")
    if Path(output.name).suffix[1:] not in (*IMAGES, "pdf"):
        raise HTTPException(415, "Предпросмотр доступен для изображений и PDF.")
    try:
        with pinned_preview(request, identifier) as store:
            return preview.from_path(store.file_path(identifier, output), page, zoom)
    except ConversionError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/jobs/{identifier}/inputs/{index}/preview")
def preview_original(
    request: Request,
    identifier: str,
    index: int,
    page: int = Query(0, ge=0),
    zoom: int = Query(1, ge=1, le=3),
):
    from app.local_files import validate_originals

    job = find_job(request, identifier)
    if job.status not in ("done", "partial") or not 0 <= index < len(job.names):
        raise HTTPException(404, "Оригинал для сравнения не найден.")
    if Path(job.names[index]).suffix.lower()[1:] not in (*IMAGES, "pdf"):
        raise HTTPException(415, "Сравнение доступно для изображений и PDF.")
    store = request.app.state.store
    try:
        with pinned_preview(request, identifier):
            if job.local_input:
                validate_originals([store._local_records(identifier)[index]])
            source = store._sources(job)[index]
            if not source.is_file():
                raise HTTPException(
                    410, "Копия оригинала уже очищена. Добавьте файл заново для предпросмотра."
                )
            return preview.from_path(source, page, zoom)
    except ConversionError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(410, "Оригинал больше недоступен. Результат можно просмотреть отдельно.") from exc


app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
