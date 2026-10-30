"""References to user originals. Only native UI can grant access to these paths."""

import shutil
from pathlib import Path

import psutil

from app.errors import ConversionError
from app.formats import AUDIO, VIDEO
from app.job_preparation import validate_formats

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
        raise ConversionError("Выберите обычный файл, а не папку.", code="native_regular_file")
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
                "Исходный файл перемещён, удалён или недоступен. Добавьте его заново.",
                code="native_source_unavailable",
            ) from exc
        if any(current[key] != record[key] for key in current):
            raise ConversionError(
                "Исходный файл изменился после выбора. Добавьте его заново.", code="native_source_changed"
            )


def check_admission(records, names, target, options, output_folder):
    validate_originals(records)
    validate_formats(names, target, options, check_engines=False)
    total = 0
    for record, name in zip(records, names, strict=True):
        extension = Path(name).suffix[1:].lower()
        limit = file_limit(extension)
        if not record["size"] or record["size"] > limit:
            raise ConversionError(
                f"«{name}»: допустим непустой файл до {limit // MIB} МБ для этого типа.",
                code="native_named_file_limit",
                parameters={"name": name, "maximum": limit // MIB},
            )
        total += record["size"]
    if total > 64 * GIB:
        raise ConversionError(
            "Общий размер задания превышает 64 ГБ. Разделите файлы на группы.", code="native_total_limit"
        )
    # Originals are not copied. Allow space for temporary + final output and autosave.
    required = total * (2 if options.video_mode == "copy" else 4) + 512 * MIB
    if shutil.disk_usage(output_folder).free < required:
        raise ConversionError(
            "Недостаточно места для результатов. Освободите место на диске приложения.",
            code="native_result_space",
        )
