"""Allowed operations independent of engines and request transports."""

from domain.errors import ConversionError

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


