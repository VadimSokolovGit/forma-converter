"""Локальные модели OCR: в исходниках и внутри PyInstaller, без загрузок при работе."""

import importlib
import os
import sys
from pathlib import Path

from infrastructure.installation import component_hint, component_hint_info
from infrastructure.paths import user_data_dir

INSTALL_HINT = component_hint("OCR — распознавание текста")
INSTALL_HINT_INFO = component_hint_info("ocr")


def tessdata_dir() -> Path:
    if os.environ.get("FORMA_TESSDATA_DIR"):
        return Path(os.environ["FORMA_TESSDATA_DIR"])
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    bundled = root / "resources" / "tessdata"
    if all((bundled / f"{lang}.traineddata").is_file() for lang in ("rus", "eng", "osd")):
        return bundled
    return user_data_dir() / "components" / "ocr" / "tessdata"


def available() -> bool:
    if not all((tessdata_dir() / f"{language}.traineddata").is_file() for language in ("rus", "eng", "osd")):
        return False
    try:
        # Models can remain from an older optional package while the native engine is absent.
        importlib.import_module("tesserocr")
    except (ImportError, OSError):
        return False
    return True
