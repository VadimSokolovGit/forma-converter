"""HTTP routes: uploads."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app import config, preview
from app.api.dependencies import upload_name
from app.api.errors import ApplicationHTTPError
from app.errors import ConversionError
from app.formats import IMAGES

router = APIRouter()


@router.post("/api/inspect")
async def inspect_file(file: UploadFile = File(...)):
    try:
        if not file.size:
            raise ApplicationHTTPError(400, "Файл пуст.", code="file_empty")
        if file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(413, "Лимит: 100 МБ на файл.", code="file_upload_limit")
        name, mime = upload_name(file)
        return {"name": name, "extension": Path(name).suffix[1:], "mime": mime}
    finally:
        await file.close()


@router.post("/api/sheets")
async def workbook_sheets(file: UploadFile = File(...)):
    from app.converters.data import sheet_names

    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Для списка листов загрузите XLSX до 100 МБ.", code="sheet_upload_limit"
            )
        if Path(upload_name(file)[0]).suffix != ".xlsx":
            raise ApplicationHTTPError(415, "Выбор листов доступен для XLSX.", code="sheet_xlsx_only")
        return {"sheets": await asyncio.to_thread(sheet_names, file.file)}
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


@router.post("/api/preview")
async def preview_upload(
    file: UploadFile = File(...), page: int | None = Query(None, ge=0), zoom: int = Query(1, ge=1, le=3)
):
    try:
        if not file.size or file.size > config.MAX_FILE_BYTES:
            raise ApplicationHTTPError(
                413, "Предпросмотр поддерживает файлы до 100 МБ.", code="preview_upload_limit"
            )
        extension = Path(upload_name(file)[0]).suffix[1:]
        if extension not in (*IMAGES, "pdf"):
            raise ApplicationHTTPError(
                415, "Предпросмотр доступен для изображений и PDF.", code="preview_types"
            )
        file.file.seek(0)
        content = file.file.read(config.MAX_FILE_BYTES + 1)
        return await asyncio.to_thread(preview.create, content, extension, page, zoom)
    except ConversionError as exc:
        raise ApplicationHTTPError(400, exc) from exc
    finally:
        await file.close()
