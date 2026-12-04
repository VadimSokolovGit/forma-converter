"""Распознавание бинарных файлов готовой библиотекой filetype."""

from pathlib import Path
from typing import BinaryIO

import filetype
from domain.formats import GROUPS

SUPPORTED_INPUTS = {extension for _, extensions in GROUPS.values() for extension in extensions}


def source_extension(path: Path) -> str:
    extension = path.suffix[1:].lower()
    if extension in SUPPORTED_INPUTS:
        return extension
    with path.open("rb") as stream:
        detected = detect_extension(stream)
    return detected[0] if detected else extension


def detect_extension(stream: BinaryIO) -> tuple[str, str] | None:
    position = stream.tell()
    try:
        stream.seek(0)
        header = stream.read(8192)
        if header.startswith(b"SQLite format 3\x00"):
            return "sqlite", "application/vnd.sqlite3"
        kind = filetype.guess(header)
        if kind and kind.extension in SUPPORTED_INPUTS:
            return kind.extension, kind.mime
        return None
    finally:
        stream.seek(position)
