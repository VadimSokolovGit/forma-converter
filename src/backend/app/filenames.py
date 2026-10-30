"""Portable display filenames, independent of HTTP and native adapters."""

import re
from pathlib import Path

from app.errors import PreparationError


def safe_name(value: str) -> str:
    name = re.split(r"[/\\]", value)[-1]
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name).strip(" .")
    stem, suffix = Path(name).stem[:100], Path(name).suffix.lower()
    if not stem or len(suffix) > 12:
        raise PreparationError("Некорректное имя файла.", code="filename_invalid")
    if stem.split(".")[0].upper() in {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *[f"COM{i}" for i in range(1, 10)],
        *[f"LPT{i}" for i in range(1, 10)],
    }:
        stem = "_" + stem
    return stem + suffix
