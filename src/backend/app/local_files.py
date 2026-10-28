"""References to user originals. Only native UI can grant access to these paths."""

import shutil
from pathlib import Path

import psutil

from app.errors import ConversionError
from app.formats import AUDIO, VIDEO, engine_for

MIB = 1024 * 1024
GIB = 1024 * MIB


def file_limit(extension):
    if extension in (*AUDIO, *VIDEO):
        return 32 * GIB
    available = psutil.virtual_memory().available
    if extension in ("csv", "tsv", "json", "xlsx"):
        return max(32 * MIB, min(256 * MIB, available // 20))
    return max(64 * MIB, min(512 * MIB, available // 4))


def fingerprint(path):
    stat = path.stat()
    if not path.is_file():
        raise ConversionError("Выберите обычный файл, а не папку.")
    return {
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime": stat.st_mtime_ns,
        "device": stat.st_dev,
        "inode": stat.st_ino,
    }


def validate_originals(records):
    for record in records:
        try:
            current = fingerprint(Path(record["path"]))
        except OSError as exc:
            raise ConversionError(
                "Исходный файл перемещён, удалён или недоступен. Добавьте его заново."
            ) from exc
        if any(current[key] != record[key] for key in current):
            raise ConversionError("Исходный файл изменился после выбора. Добавьте его заново.")


def check_admission(records, names, target, options, output_folder):
    validate_originals(records)
    total = 0
    for record, name in zip(records, names, strict=True):
        extension = Path(name).suffix[1:].lower()
        limit = file_limit(extension)
        if not record["size"] or record["size"] > limit:
            raise ConversionError(f"«{name}»: допустим непустой файл до {limit // MIB} МБ для этого типа.")
        if options.operation != "convert":
            from app.converters.compression import validate

            validate(extension, target, options)
        elif not engine_for(extension, target):
            raise ConversionError(f"Преобразование {extension.upper()} → {target.upper()} не поддерживается.")
        total += record["size"]
    if total > 64 * GIB:
        raise ConversionError("Общий размер задания превышает 64 ГБ. Разделите файлы на группы.")
    # Originals are not copied. Allow space for temporary + final output and autosave.
    required = total * (2 if options.video_mode == "copy" else 4) + 512 * MIB
    if shutil.disk_usage(output_folder).free < required:
        raise ConversionError("Недостаточно места для результатов. Освободите место на диске приложения.")
