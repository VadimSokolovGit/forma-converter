"""Миниатюры готовыми Pillow/PDFium. Исходники предпросмотра не сохраняются."""

import base64
import io
import threading
from collections import OrderedDict
from pathlib import Path

import pypdfium2 as pdfium
from domain.errors import ConversionError
from PIL import Image, ImageOps

from infrastructure.config import MAX_FILE_BYTES, MAX_PAGES, MAX_PIXELS
from infrastructure.engines.converters.images import rgb
from infrastructure.engines.converters.pdf import PDFIUM_LOCK

_slots = threading.BoundedSemaphore(2)
_cache = OrderedDict()
_cache_lock = threading.Lock()
_cache_bytes = 0
_CACHE_BYTES = 64 * 1024 * 1024
_CACHE_ITEMS = 32


def thumbnail(image, zoom=1):
    image.thumbnail((800 * zoom, 1100 * zoom), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    from domain.models import Options

    from infrastructure.engines.converters.photo_settings import prepare_color

    display = (
        prepare_color(image, "png", Options(color_profile="srgb", photo_metadata="remove"))
        if image.info.get("icc_profile")
        else image.copy()
    )
    with display, rgb(display) as opaque:
        opaque.save(buffer, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _render(content: bytes | Path, extension: str, page=None, zoom=1) -> dict:
    if zoom not in (1, 2, 3) or page is not None and page < 0:
        raise ConversionError(
            "Некорректная страница или масштаб предпросмотра.", code="preview_page_zoom_invalid"
        )
    size = content.stat().st_size if isinstance(content, Path) else len(content)
    if not size or size > MAX_FILE_BYTES:
        raise ConversionError("Для предпросмотра нужен непустой файл до 100 МБ.", code="preview_file_limit")
    try:
        if extension == "pdf":
            with (
                PDFIUM_LOCK,
                pdfium.PdfDocument(str(content) if isinstance(content, Path) else content) as document,
            ):
                count = len(document)
                if not count or count > MAX_PAGES:
                    raise ConversionError(
                        f"Предпросмотр поддерживает PDF до {MAX_PAGES} страниц.",
                        code="preview_pdf_pages_limit",
                        parameters={"maximum": MAX_PAGES},
                    )
                pages = []
                if page is not None and page >= count:
                    raise ConversionError("Такой страницы в PDF нет.", code="preview_page_missing")
                for index in [page] if page is not None else range(min(count, 4)):
                    pdf_page = document[index]
                    try:
                        width, height = pdf_page.get_size()
                        if width <= 0 or height <= 0:
                            raise ConversionError(
                                "В PDF некорректный размер страницы.", code="pdf_page_size_invalid"
                            )
                        scale = min(800 * zoom / width, 1100 * zoom / height)
                        bitmap = pdf_page.render(scale=scale)
                        try:
                            with bitmap.to_pil() as image:
                                pages.append(
                                    {
                                        "number": index + 1,
                                        "image": thumbnail(image, zoom),
                                        "width": round(width),
                                        "height": round(height),
                                    }
                                )
                        finally:
                            bitmap.close()
                    finally:
                        pdf_page.close()
                return {"kind": "pdf", "pages": pages, "page_count": count, "size": size}
        from infrastructure.engines.converters.special_images import RAW, raw_thumbnail, svg_image

        source_size = None
        if isinstance(content, Path) and extension in (*RAW, "svg"):
            content = content.read_bytes()
        if extension in RAW:
            prepared, width, height = raw_thumbnail(content)
            source_size = width, height
        else:
            prepared = svg_image(content) if extension == "svg" else None
        with (
            prepared
            if prepared is not None
            else Image.open(content if isinstance(content, Path) else io.BytesIO(content)) as image
        ):
            if image.width * image.height > MAX_PIXELS:
                raise ConversionError(
                    "Изображение больше 40 мегапикселей. Уменьшите его для предпросмотра.",
                    code="preview_pixels_limit",
                )
            count = getattr(image, "n_frames", 1)
            with ImageOps.exif_transpose(image) as corrected:
                width, height = source_size or corrected.size
                return {
                    "kind": "image",
                    "pages": [
                        {"number": 1, "image": thumbnail(corrected, zoom), "width": width, "height": height}
                    ],
                    "page_count": count,
                    "size": size,
                }
    except Image.DecompressionBombError as exc:
        raise ConversionError("Изображение больше 40 мегапикселей.", code="image_pixels_limit") from exc
    except Exception as exc:
        if isinstance(exc, ConversionError):
            raise
        raise ConversionError(
            "Предпросмотр недоступен: проверьте, что файл открывается и не защищён паролем.",
            code="preview_read_failed",
        ) from exc


def create(content: bytes, extension: str, page=None, zoom=1) -> dict:
    # Wait for capacity instead of rejecting a third pane/thumbnail request.
    with _slots:
        return _render(content, extension, page, zoom)


def from_path(path: Path, page=None, zoom=1):
    global _cache_bytes
    path = path.resolve()
    stat = path.stat()
    if stat.st_size > MAX_FILE_BYTES:
        raise ConversionError(
            "Файл больше 100 МБ. Откройте сохранённый результат обычной программой.",
            code="preview_saved_limit",
        )
    from infrastructure.files.inspection import source_extension

    key = (str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino, page, zoom)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key][0]
    # Admit before file IO/decoding, so waiting requests do not hold full-file buffers.
    with _slots:
        with _cache_lock:
            if key in _cache:
                _cache.move_to_end(key)
                return _cache[key][0]
        data = _render(path, source_extension(path), page, zoom)
        current = path.stat()
        if (current.st_size, current.st_mtime_ns, current.st_ctime_ns, current.st_ino) != key[1:5]:
            raise ConversionError(
                "Исходный файл изменился во время предпросмотра. Добавьте его заново.",
                code="preview_source_changed",
            )
        weight = sum(len(item["image"]) for item in data["pages"])
        with _cache_lock:
            if key not in _cache and weight <= _CACHE_BYTES:
                _cache[key] = (data, weight)
                _cache_bytes += weight
                while len(_cache) > _CACHE_ITEMS or _cache_bytes > _CACHE_BYTES:
                    _, (_, removed) = _cache.popitem(last=False)
                    _cache_bytes -= removed
        return data
