"""HTTP routes: uploads."""

import asyncio
from pathlib import Path

from domain.errors import ConversionError
from domain.formats import IMAGES, SQLITE
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from infrastructure import config

from api.dependencies import upload_name
from api.errors import ApplicationHTTPError

router = APIRouter()


@router.post("/api/inspect")
async def inspect_file(request: Request, file: UploadFile = File(...)):
    try:
        if not file.size:
            raise ApplicationHTTPError(400, "Файл пуст.", code="file_empty")
        if file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(413, "Лимит: 100 МБ на файл.", code="file_upload_limit")
        name, mime = upload_name(file, request.app.state.features.inspection)
        return {"name": name, "extension": Path(name).suffix[1:], "mime": mime}
    finally:
        await file.close()


@router.post("/api/sheets")
async def workbook_sheets(request: Request, file: UploadFile = File(...)):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Для списка листов загрузите XLSX до 100 МБ.", code="sheet_upload_limit"
            )
        if Path(upload_name(file, request.app.state.features.inspection)[0]).suffix != ".xlsx":
            raise ApplicationHTTPError(415, "Выбор листов доступен для XLSX.", code="sheet_xlsx_only")
        names = await asyncio.to_thread(request.app.state.features.inspection.sheet_names, file.file)
        return {"sheets": names}
    except HTTPException:
        raise
    except Exception as exc:
        raise ApplicationHTTPError(
            400,
            "Не удалось прочитать листы XLSX. Проверьте файл и отсутствие пароля.",
            code="sheet_read_failed",
        ) from exc
    finally:
        await file.close()


@router.post("/api/database")
async def database_tables(request: Request, file: UploadFile = File(...),
                          table: str | None = Query(None, max_length=1024)):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(413, "Предпросмотр поддерживает файлы до 100 МБ.",
                                       code="preview_upload_limit")
        if Path(upload_name(file, request.app.state.features.inspection)[0]).suffix[1:] not in SQLITE:
            raise ApplicationHTTPError(415, "Файл не является базой SQLite.", code="sqlite_invalid")
        return await asyncio.to_thread(request.app.state.features.inspection.database_tables,
                                       file.file, table)
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        await file.close()


@router.post("/api/preview")
async def preview_upload(
    request: Request,
    file: UploadFile = File(...), page: int | None = Query(None, ge=0), zoom: int = Query(1, ge=1, le=3)
):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Предпросмотр поддерживает файлы до 100 МБ.", code="preview_upload_limit"
            )
        extension = Path(upload_name(file, request.app.state.features.inspection)[0]).suffix[1:]
        if extension not in (*IMAGES, "pdf"):
            raise ApplicationHTTPError(
                415, "Предпросмотр доступен для изображений и PDF.", code="preview_types"
            )
        file.file.seek(0)
        content = file.file.read(config.MAX_FILE_BYTES + 1)
        return await asyncio.to_thread(
            request.app.state.features.previews.create, content, extension, page, zoom
        )
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        await file.close()
