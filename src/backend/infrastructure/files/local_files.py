"""References to user originals. Only native UI can grant access to these paths."""

import shutil
from pathlib import Path

import psutil
from domain.errors import ConversionError
from domain.formats import AUDIO, VIDEO

MIB = 1024 * 1024
GIB = 1024 * MIB


def file_limit(extension):
    if extension in (*AUDIO, *VIDEO):
        return 32 * GIB
    available = psutil.virtual_memory().available
    if extension in ("csv", "tsv", "json", "xlsx", "sqlite", "sqlite3", "db"):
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




def free_space(folder):
    return shutil.disk_usage(folder).free
