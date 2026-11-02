import io
from pathlib import Path

from domain.errors import ConversionError
from domain.models import Options
from PIL import Image, ImageCms, ImageOps, ImageSequence
from pillow_heif import register_heif_opener

from infrastructure.config import MAX_PAGES, MAX_PIXELS

register_heif_opener()
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
FORMAT_NAMES = {"jpg": "JPEG", "tiff": "TIFF", "ico": "ICO"}


def rgb(image: Image.Image, color: str = "#ffffff") -> Image.Image:
    """Прозрачность при экспорте в JPEG/PDF заменяется белым фоном."""
    if image.mode in ("CMYK", "LAB") and image.info.get("icc_profile"):
        from infrastructure.engines.converters.photo_settings import prepare_color

        managed = prepare_color(image, "png", Options(color_profile="srgb"))
        try:
            return rgb(managed, color)
        finally:
            managed.close()
    rgba = image.convert("RGBA")
    swatch = Image.new("RGB", (1, 1), color)
    if image.info.get("icc_profile"):
        from infrastructure.engines.converters.photo_settings import profile, srgb_profile

        converted = ImageCms.profileToProfile(
            swatch,
            ImageCms.ImageCmsProfile(io.BytesIO(srgb_profile())),
            profile(image.info["icc_profile"]),
            outputMode="RGB",
        )
        swatch.close()
        swatch = converted
    background = Image.new("RGB", rgba.size, swatch.getpixel((0, 0)))
    swatch.close()
    background.paste(rgba, mask=rgba.getchannel("A"))
    rgba.close()
    background.info = dict(image.info)
    return background


def load_frames(source: Path, all_frames: bool = False) -> list[Image.Image]:
    from infrastructure.engines.converters.special_images import RAW, raw_image, svg_image

    if source.suffix.lower() == ".svg":
        return [svg_image(source.read_bytes())]
    if source.suffix.lower()[1:] in RAW:
        return [raw_image(source)]
    with Image.open(source) as image:
        if image.width * image.height > MAX_PIXELS:
            raise ConversionError(
                "Изображение слишком большое: максимум 40 мегапикселей.", code="image_input_pixels"
            )
        count = getattr(image, "n_frames", 1) if all_frames else 1
        if count > MAX_PAGES:
            raise ConversionError(
                f"Слишком много кадров: максимум {MAX_PAGES}.",
                code="image_frames_limit",
                parameters={"maximum": MAX_PAGES},
            )
        frames = []
        total = 0
        for frame in ImageSequence.Iterator(image):
            total += frame.width * frame.height
            if total > MAX_PIXELS * 2:
                raise ConversionError("Суммарный размер кадров слишком большой.", code="image_frames_pixels")
            copy = ImageOps.exif_transpose(frame).copy()
            copy.info["duration"] = frame.info.get("duration", 100)
            frames.append(copy)
            if len(frames) >= count:
                break
        return frames


def fit(image: Image.Image, max_side: int | None) -> Image.Image:
    """Уменьшает кадр так, чтобы длинная сторона не превышала max_side; увеличение не выполняется."""
    if max_side and max(image.size) > max_side:
        image = image.copy()
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return image


def save_image(image: Image.Image, output: Path, target: str, options: Options) -> None:
    from infrastructure.engines.converters.photo_settings import prepare_color, save_metadata

    original = image
    image = prepare_color(original, target, options)
    managed = image
    settings = save_metadata(original, image, target, options)
    if target in ("jpg", "bmp") and image.mode != "CMYK":
        image = rgb(image, options.photo_background)
    if target in ("jpg", "webp", "avif"):
        settings["quality"] = options.quality
    if target == "jpg":
        settings["optimize"] = True
    if target == "png" and options.operation == "compress":
        settings.update(
            optimize=True, compress_level={"fast": 1, "balanced": 6, "small": 9}[options.compression_level]
        )
    if target == "ico":
        image = image.convert("RGBA")
        image.thumbnail((256, 256))
    if target == "tiff":
        settings["compression"] = "tiff_lzw"
    try:
        image.save(output, format=FORMAT_NAMES.get(target, target.upper()), **settings)
    finally:
        image.close()
        if managed is not image:
            managed.close()


def convert(source: Path, output: Path, target: str, options: Options) -> list[Path]:
    from infrastructure.engines.converters.input_rotation import rotate_frames

    preserve_frames = target in ("gif", "webp", "tiff", "pdf")
    frames = rotate_frames(load_frames(source, all_frames=preserve_frames), options.rotation)
    if options.max_side:
        frames = [fit(frame, options.max_side) for frame in frames]
    try:
        if target == "pdf":
            from infrastructure.engines.converters.photo_settings import prepare_color

            prepared = [prepare_color(frame, "pdf", options) for frame in frames]
            pages = [rgb(frame, options.photo_background) for frame in prepared]
            for frame in prepared:
                frame.close()
            try:
                pages[0].save(output, "PDF", save_all=True, append_images=pages[1:], resolution=options.dpi)
            finally:
                for page in pages:
                    page.close()
        elif len(frames) > 1:
            from infrastructure.engines.converters.photo_settings import prepare_color, save_metadata

            originals = frames
            frame_options = options
            if (
                len({frame.info.get("icc_profile") for frame in originals}) > 1
                and options.color_profile == "preserve"
            ):
                from infrastructure.processes.execution import warn

                warn(
                    "Цветовые профили кадров различаются: они приведены к общему sRGB.",
                    code="warning_frame_profiles",
                )
                frame_options = options.model_copy(update={"color_profile": "srgb"})
            frames = [prepare_color(frame, target, frame_options) for frame in originals]
            metadata = save_metadata(originals[0], frames[0], target, options)
            for frame in originals:
                frame.close()
            frames[0].save(
                output,
                FORMAT_NAMES.get(target, target.upper()),
                save_all=True,
                append_images=frames[1:],
                duration=[f.info.get("duration", 100) for f in frames],
                **metadata,
                loop=0,
                **({"quality": options.quality} if target == "webp" else {}),
            )
        else:
            save_image(frames[0], output, target, options)
    finally:
        for frame in frames:
            frame.close()
    return [output]
