"""ICC transforms use LittleCMS; EXIF is rebuilt without thumbnails or opaque vendor blocks."""

import io
from functools import lru_cache

from domain.errors import ConversionError
from PIL import Image, ImageCms

from infrastructure.processes.execution import warn

PROFILE_FORMATS = {"jpg", "png", "webp", "tiff", "avif"}
EXIF_FORMATS = PROFILE_FORMATS


@lru_cache(maxsize=1)
def srgb_profile():
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def profile(data):
    if len(data) > 4 * 1024 * 1024:
        raise ConversionError("ICC-профиль слишком большой.", code="photo_icc_limit")
    try:
        return ImageCms.ImageCmsProfile(io.BytesIO(data))
    except (OSError, ValueError, ImageCms.PyCMSError) as exc:
        raise ConversionError(
            "ICC-профиль повреждён. Выберите «Удалить профиль» для экспорта без него.",
            code="photo_icc_invalid",
        ) from exc


def prepare_color(image, target, options):
    result = image.copy()
    icc = image.info.get("icc_profile")
    convert = options.color_profile == "srgb"
    if icc and options.color_profile != "remove":
        source = profile(icc)
        space = source.profile.xcolor_space.strip()
        expected = (
            "CMYK"
            if image.mode == "CMYK"
            else "Lab"
            if image.mode == "LAB"
            else "GRAY"
            if image.mode in ("L", "LA")
            else "RGB"
        )
        if space.upper() != expected.upper():
            raise ConversionError(
                "ICC-профиль не соответствует цветовой модели изображения.", code="photo_icc_mismatch"
            )
        convert |= (
            image.mode in ("L", "LA")
            or target not in PROFILE_FORMATS
            or (image.mode in ("CMYK", "LAB") and target not in ("jpg", "tiff"))
            or (image.mode == "LAB" and target == "jpg")
        )
        if convert:
            if options.color_profile == "preserve":
                warn(
                    "Для выбранного формата цветовая модель приведена к sRGB; исходный ICC заменён.",
                    code="warning_srgb_conversion",
                )
            alpha = (
                image.convert("RGBA").getchannel("A")
                if image.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in image.info
                else None
            )
            base = (
                image
                if image.mode in ("RGB", "CMYK", "LAB", "L")
                else image.getchannel("L")
                if image.mode == "LA"
                else image.convert("RGB")
            )
            try:
                result.close()
                result = ImageCms.profileToProfile(
                    base, source, ImageCms.ImageCmsProfile(io.BytesIO(srgb_profile())), outputMode="RGB"
                )
                if alpha is not None:
                    result.putalpha(alpha)
            except (OSError, ValueError, ImageCms.PyCMSError) as exc:
                raise ConversionError(
                    "Не удалось преобразовать цветовой профиль в sRGB.", code="photo_srgb_failed"
                ) from exc
            icc = srgb_profile()
    elif convert:
        # Untagged RGB is explicitly assumed to be sRGB; unknown CMYK is not guessed silently.
        if image.mode not in ("RGB", "RGBA", "L", "LA", "P", "PA", "1"):
            raise ConversionError(
                "У изображения нет ICC-профиля: точное преобразование CMYK/Lab в sRGB невозможно.",
                code="photo_icc_missing",
            )
        if image.mode not in ("RGB", "RGBA"):
            alpha = image.mode in ("LA", "PA") or "transparency" in image.info
            result.close()
            result = image.convert("RGBA" if alpha else "RGB")
        icc = srgb_profile()
    if options.color_profile == "remove":
        icc = None
    if result.mode in ("CMYK", "LAB") and target not in ("jpg", "tiff"):
        result = result.convert("RGB")
    result.info = {"icc_profile": icc} if icc and target in PROFILE_FORMATS else {}
    result.info["forma_srgb"] = bool(convert and options.color_profile != "remove")
    result.info["duration"] = image.info.get("duration", 100)
    if result.mode == image.mode and "transparency" in image.info:
        result.info["transparency"] = image.info["transparency"]
    if icc and target not in PROFILE_FORMATS:
        warn("Этот формат не хранит исходный ICC. Цвет подготовлен для sRGB.", code="warning_icc_unsupported")
    return result


def exif_bytes(image, options, converted_srgb=False):
    if options.photo_metadata == "remove":
        return b""
    try:
        source = image.getexif()
        clean = Image.Exif()
        for tag in (270, 271, 272, 305, 306, 315, 33432, 40091, 40092, 40093, 40094, 40095):
            if tag in source:
                clean[tag] = source[tag]
        if 34665 in source:
            detail = dict(source.get_ifd(34665))
            if converted_srgb and 40961 in detail:
                detail[40961] = 1
            for tag in (37500, 40965):
                detail.pop(tag, None)
            if 40962 in detail:
                detail[40962] = image.width
            if 40963 in detail:
                detail[40963] = image.height
            if detail:
                clean[34665] = detail
        if options.photo_metadata == "preserve" and 34853 in source:
            clean[34853] = dict(source.get_ifd(34853))
        return clean.tobytes() if clean else b""
    except (OSError, ValueError, TypeError) as exc:
        raise ConversionError(
            "Не удалось прочитать EXIF. Выберите «Удалить все EXIF».", code="photo_exif_invalid"
        ) from exc


def save_metadata(original, prepared, target, options):
    settings = {}
    if prepared.info.get("icc_profile") and target in PROFILE_FORMATS:
        settings["icc_profile"] = prepared.info["icc_profile"]
    exif = exif_bytes(original, options, prepared.info.get("forma_srgb", False))
    if exif and target in EXIF_FORMATS:
        settings["exif"] = exif
    elif exif:
        warn("Выходной формат не поддерживает сохранение EXIF.", code="warning_exif_unsupported")
    return settings
