"""Full-resolution, single-frame editor sources; thumbnails are never used as originals."""

import base64
import io

from domain.errors import ConversionError
from domain.models import Options
from PIL import Image, ImageOps

from infrastructure.config import MAX_FILE_BYTES, MAX_PIXELS
from infrastructure.engines.converters.photo_settings import prepare_color

EDITABLE = {"png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "heic", "heif", "avif", "ico"}


def source(content, extension):
    if extension not in EDITABLE:
        raise ConversionError(
            "Для фотографий используйте этот редактор, для PDF — редактор страниц.", code="image_editor_types"
        )
    if not content or len(content) > MAX_FILE_BYTES:
        raise ConversionError("Редактор принимает изображения до 100 МБ.", code="image_editor_bytes")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ConversionError(
                    "Редактор принимает изображения до 40 мегапикселей.", code="image_editor_pixels"
                )
            if getattr(image, "n_frames", 1) != 1:
                raise ConversionError(
                    "Для редактирования выберите статичное одностраничное изображение.",
                    code="image_editor_frames",
                )
            with ImageOps.exif_transpose(image) as corrected:
                with prepare_color(
                    corrected, "png", Options(color_profile="srgb", photo_metadata="remove")
                ) as managed:
                    with managed.convert("RGBA") as rgba:
                        result = io.BytesIO()
                        rgba.save(result, "PNG")
                        return {
                            "image": "data:image/png;base64," + base64.b64encode(result.getvalue()).decode(),
                            "width": rgba.width,
                            "height": rgba.height,
                        }
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(
            "Не удалось открыть изображение в редакторе.", code="image_editor_failed"
        ) from exc
