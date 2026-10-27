from pathlib import Path

from PIL import Image, ImageOps, ImageSequence
from pillow_heif import register_heif_opener

from app.config import MAX_PAGES, MAX_PIXELS
from app.errors import ConversionError
from app.models import Options

register_heif_opener()
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
FORMAT_NAMES = {"jpg": "JPEG", "tiff": "TIFF", "ico": "ICO"}


def rgb(image: Image.Image) -> Image.Image:
    """Прозрачность при экспорте в JPEG/PDF заменяется белым фоном."""
    rgba = image.convert("RGBA")
    background = Image.new("RGB", rgba.size, "white")
    background.paste(rgba, mask=rgba.getchannel("A"))
    return background


def load_frames(source: Path, all_frames: bool = False) -> list[Image.Image]:
    from app.converters.special_images import RAW, raw_image, svg_image

    if source.suffix.lower() == ".svg":
        return [svg_image(source.read_bytes())]
    if source.suffix.lower()[1:] in RAW:
        return [raw_image(source)]
    with Image.open(source) as image:
        if image.width * image.height > MAX_PIXELS:
            raise ConversionError("Изображение слишком большое: максимум 40 мегапикселей.")
        count = getattr(image, "n_frames", 1) if all_frames else 1
        if count > MAX_PAGES:
            raise ConversionError(f"Слишком много кадров: максимум {MAX_PAGES}.")
        frames = []
        total = 0
        for frame in ImageSequence.Iterator(image):
            total += frame.width * frame.height
            if total > MAX_PIXELS * 2:
                raise ConversionError("Суммарный размер кадров слишком большой.")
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
    settings = {}
    if target in ("jpg", "bmp"):
        image = rgb(image)
    if target in ("jpg", "webp", "avif"):
        settings["quality"] = options.quality
    if target == "jpg":
        settings["optimize"] = True
    if target == "ico":
        image = image.convert("RGBA")
        image.thumbnail((256, 256))
    if target == "tiff":
        settings["compression"] = "tiff_lzw"
    image.save(output, format=FORMAT_NAMES.get(target, target.upper()), **settings)


def convert(source: Path, output: Path, target: str, options: Options) -> list[Path]:
    preserve_frames = target in ("gif", "webp", "tiff", "pdf")
    frames = load_frames(source, all_frames=preserve_frames)
    if options.max_side:
        frames = [fit(frame, options.max_side) for frame in frames]
    try:
        if target == "pdf":
            pages = [rgb(frame) for frame in frames]
            try:
                pages[0].save(output, "PDF", save_all=True, append_images=pages[1:], resolution=options.dpi)
            finally:
                for page in pages:
                    page.close()
        elif len(frames) > 1:
            frames[0].save(
                output,
                FORMAT_NAMES.get(target, target.upper()),
                save_all=True,
                append_images=frames[1:],
                duration=[f.info.get("duration", 100) for f in frames],
                loop=0,
                **({"quality": options.quality} if target == "webp" else {}),
            )
        else:
            save_image(frames[0], output, target, options)
    finally:
        for frame in frames:
            frame.close()
    return [output]
