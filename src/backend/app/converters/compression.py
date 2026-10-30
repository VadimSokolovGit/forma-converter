"""File-size reduction and safe archive operations using existing engines."""

import shutil
import tarfile
import zipfile

import py7zr

from app.errors import ConversionError
from app.execution import check_cancelled, warn

ARCHIVES = {"zip", "7z", "tar", "tgz", "gz", "bz2", "xz"}
IMAGES = {"jpg", "jpeg", "png", "webp"}
MEDIA = {"mp4", "mkv", "mov", "webm", "mp3", "m4a", "ogg", "opus"}


def validate(extension, target, options):
    if options.operation == "pdfedit" and extension == "pdf" and target == "pdf":
        return
    if options.operation == "pack" and target in {"zip", "7z", "tgz", "xz"}:
        return
    if options.operation == "extract" and extension in ARCHIVES:
        return
    if options.operation == "compress" and extension in IMAGES | MEDIA | {"pdf"}:
        return
    raise ConversionError(
        "Этот файл не поддерживает выбранную операцию. Выберите упаковку в архив.",
        code="unsupported_operation",
    )


def convert(source, output, target, options):
    from app.converters import archives, images, media

    extension = source.suffix.lower()[1:]
    validate(extension, target, options)
    check_cancelled()
    if options.operation == "pdfedit":
        from app.converters.pdf_editor import convert as edit

        return edit(source, output, target, options)
    level = {"fast": 1, "balanced": 6, "small": 9}[options.compression_level]
    if options.operation == "pack":
        # The output stem comes from the original name, unlike the numbered upload path.
        name = output.stem + source.suffix
        if target == "zip":
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as archive:
                archive.write(source, name)
        elif target == "7z":
            with py7zr.SevenZipFile(
                output, "w", filters=[{"id": py7zr.FILTER_LZMA2, "preset": level}]
            ) as archive:
                archive.write(source, name)
        else:
            output = output.with_suffix(".tar.gz" if target == "tgz" else ".tar.xz")
            with tarfile.open(
                output,
                "w:gz" if target == "tgz" else "w:xz",
                **({"compresslevel": level} if target == "tgz" else {"preset": level}),
            ) as archive:
                archive.add(source, arcname=name, recursive=False)
        return [output]
    if options.operation == "extract":
        root = output.parent / "extracted"
        root.mkdir()
        archives.unpack(source, root, output.stem, selected=options.archive_members)
        paths = sorted(p for p in root.rglob("*") if p.is_file())
        if not paths:
            raise ConversionError("В архиве нет файлов.", code="archive_no_files")
        # Flatten with stable indices; preserve the original relative path in the filename.
        results = []
        for index, path in enumerate(paths):
            check_cancelled()
            destination = output.parent / f"{index + 1:04d} — {path.name}"
            path.replace(destination)
            results.append(destination)
        return results
    if options.compression_target_bytes:
        from app.converters.target_size import convert as sized

        return sized(source, output.with_suffix(source.suffix), options)
    output = output.with_suffix(source.suffix)
    quality = {"fast": 85, "balanced": 75, "small": 55}[options.compression_level]
    settings = options.model_copy(
        update={"quality": quality, "video_mode": "encode", "video_speed": "balanced"}
    )
    if extension == "png":
        from PIL import Image

        with Image.open(source) as image:
            if getattr(image, "n_frames", 1) > 1:
                raise ConversionError(
                    "Для анимированного PNG используйте упаковку без потерь.", code="compression_animated_png"
                )
        images.convert(source, output, "png", settings)
    elif extension in IMAGES:
        images.convert(source, output, "jpg" if extension == "jpeg" else extension, settings)
        warn(
            "JPEG/WebP: возможно снижение качества. PNG оптимизируется без потери пикселей.",
            code="warning_image_compression",
        )
    elif extension == "pdf":
        from pypdf import PdfReader, PdfWriter

        with PdfWriter() as writer:
            writer.append(PdfReader(source))
            for page in writer.pages:
                check_cancelled()
                page.compress_content_streams(level=level)
            writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
            writer.write(output)
    else:
        media.convert(source, output, extension, settings)
        warn(
            "Медиа перекодировано с потерей качества; проверьте дорожки и субтитры.",
            code="warning_media_compression",
        )
    metadata_change = extension in IMAGES and (
        options.photo_metadata != "preserve" or options.color_profile != "preserve" or options.rotation
    )
    if output.stat().st_size >= source.stat().st_size and not metadata_change:
        shutil.copyfile(source, output)
        warn(
            "Уменьшить размер не удалось: сохранена исходная версия без дополнительных потерь.",
            code="warning_original_kept",
        )
    return [output]
