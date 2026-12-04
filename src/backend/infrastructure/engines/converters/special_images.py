"""SVG через resvg и фотографии камер через LibRaw; общий экспорт — Pillow."""

import io
import re

from defusedxml import ElementTree
from domain.errors import ConversionError
from PIL import Image, ImageOps

from infrastructure.config import MAX_PIXELS
from infrastructure.processes.execution import report

RAW = ("raw", "dng", "cr2", "cr3", "nef", "nrw", "arw", "orf", "raf", "rw2", "pef", "srw")


def svg_image(content: bytes):
    import resvg_py

    root = ElementTree.fromstring(content)
    if root.tag.split("}")[-1] != "svg":
        raise ConversionError("В файле нет корневого элемента SVG.", code="svg_root_missing")
    for node in root.iter():
        for key, value in node.attrib.items():
            if key.split("}")[-1] in ("href", "src") and not (
                value.startswith("#") or value.startswith("data:image/")
            ):
                raise ConversionError(
                    "SVG содержит внешний ресурс. Встройте изображения в SVG и повторите.",
                    code="svg_external_image",
                )
        css = " ".join(node.attrib.values()) + (node.text or "")
        if "@import" in css.lower() or any(
            not link.strip(" '\"").startswith("#") for link in re.findall(r"url\((.*?)\)", css, re.I)
        ):
            raise ConversionError(
                "SVG содержит внешние стили или ресурсы. Встройте их в файл.", code="svg_external_styles"
            )
    units = {"": 1, "px": 1, "pt": 96 / 72, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96}

    def length(value):
        match = re.fullmatch(r"\s*([\d.]+)(px|pt|mm|cm|in)?\s*", value or "")
        return float(match[1]) * units[match[2] or ""] if match else None

    view = [float(v) for v in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if v]
    width, height = length(root.get("width")), length(root.get("height"))
    ratio = view[2] / view[3] if len(view) == 4 and view[2] > 0 and view[3] > 0 else 2
    width = width or (height * ratio if height else view[2] if len(view) == 4 else 300)
    height = height or width / ratio
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS or max(width, height) > 16000:
        raise ConversionError(
            "SVG слишком большой: максимум 40 мегапикселей и 16000 px на сторону.", code="svg_size_limit"
        )
    rendered = resvg_py.svg_to_bytes(
        svg_string=ElementTree.tostring(root, encoding="unicode"), width=round(width), height=round(height)
    )
    with Image.open(io.BytesIO(rendered)) as image:
        return image.copy()


def raw_image(source):
    import rawpy

    report(None, "Проявляем RAW · LibRaw", code="progress_raw")
    with rawpy.imread(io.BytesIO(source) if isinstance(source, bytes) else str(source)) as raw:
        pixels = raw.sizes.width * raw.sizes.height
        if pixels > MAX_PIXELS * 4:
            raise ConversionError("RAW слишком большой: максимум 160 мегапикселей.", code="raw_size_limit")
        data = raw.postprocess(use_camera_wb=True, output_bps=8, half_size=pixels > MAX_PIXELS)
    return Image.fromarray(data)


def raw_thumbnail(content):
    """Читает встроенный JPEG/bitmap без unpack() и проявки RAW-сенсора."""
    import rawpy

    with rawpy.RawPy() as raw:
        raw.open_buffer(io.BytesIO(content))
        width, height, flip = raw.sizes.width, raw.sizes.height, raw.sizes.flip
        try:
            thumb = raw.extract_thumb()
        except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError) as exc:
            raise ConversionError(
                "В RAW нет доступной встроенной миниатюры. Файл можно конвертировать без предпросмотра.",
                code="raw_thumbnail_missing",
            ) from exc
        if thumb.format == rawpy.ThumbFormat.JPEG:
            with Image.open(io.BytesIO(thumb.data)) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise ConversionError(
                        "Встроенная миниатюра RAW слишком большая.", code="raw_thumbnail_limit"
                    )
                has_rotation = image.getexif().get(274, 1) != 1
                prepared = ImageOps.exif_transpose(image)
        elif thumb.format == rawpy.ThumbFormat.BITMAP:
            if thumb.data.shape[0] * thumb.data.shape[1] > MAX_PIXELS:
                raise ConversionError("Встроенная миниатюра RAW слишком большая.", code="raw_thumbnail_limit")
            prepared, has_rotation = Image.fromarray(thumb.data), False
        else:
            raise ConversionError(
                "Формат встроенной миниатюры RAW не поддерживается.", code="raw_thumbnail_format"
            )
        if not has_rotation and flip in (3, 5, 6):
            rotated = prepared.rotate({3: 180, 5: 90, 6: 270}[flip], expand=True)
            prepared.close()
            prepared = rotated
        if flip in (5, 6):
            width, height = height, width
        return prepared, width, height
