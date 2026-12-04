"""Поиск внешних движков. Не скачивает программы при конвертации."""

import importlib.util
import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path

from infrastructure.engines.ocr_resources import INSTALL_HINT as OCR_INSTALL_HINT
from infrastructure.engines.ocr_resources import available as ocr_available
from infrastructure.installation import component_hint, component_hint_info
from infrastructure.paths import user_data_dir


@lru_cache
def pandoc() -> str | None:
    configured = os.environ.get("PANDOC_PATH") or shutil.which("pandoc")
    if configured and Path(configured).is_file():
        return configured
    try:
        import pypandoc

        return pypandoc.get_pandoc_path()
    except (ImportError, OSError):
        return None


@lru_cache
def calibre() -> str | None:
    from infrastructure.config import PATHS

    candidates = [os.environ.get("CALIBRE_PATH"), shutil.which("ebook-convert")]
    if sys.platform == "darwin":
        candidates += [
            str(PATHS.backend / "resources/calibre.app/Contents/MacOS/ebook-convert"),
            str(Path(sys.executable).parent.parent / "Resources/calibre.app/Contents/MacOS/ebook-convert"),
            "/Applications/calibre.app/Contents/MacOS/ebook-convert",
        ]
    candidates += [
        str(PATHS.backend / "resources/calibre/ebook-convert.exe"),
        str(user_data_dir() / "components/books/calibre/ebook-convert.exe"),
        str(PATHS.root / "storage/engines/Calibre/ebook-convert.exe"),
    ]
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if root:
            candidates.append(str(Path(root) / "Calibre2/ebook-convert.exe"))
    return next((p for p in candidates if p and Path(p).is_file()), None)


@lru_cache
def libreoffice() -> str | None:
    candidates = [os.environ.get("LIBREOFFICE_PATH"), shutil.which("soffice"), shutil.which("libreoffice")]
    if sys.platform == "darwin":
        candidates += ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if root:
            candidates.append(str(Path(root) / "LibreOffice/program/soffice.exe"))
    return next((p for p in candidates if p and Path(p).is_file()), None)


@lru_cache
def ms_office(family: str) -> bool:
    if sys.platform != "win32" or importlib.util.find_spec("win32com") is None:
        return False
    import winreg

    app = {
        "document": "Word.Application",
        "spreadsheet": "Excel.Application",
        "presentation": "PowerPoint.Application",
    }[family]
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, app + "\\CLSID"):
            return True
    except OSError:
        return False


@lru_cache
def ffmpeg() -> str | None:
    configured = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg")
    if configured and Path(configured).is_file():
        return configured
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def capabilities() -> dict:
    office = libreoffice()
    return {
        "images": {"available": True, "name": "Pillow + libheif"},
        "pdf": {"available": True, "name": "PDFium + pypdf + pdf2docx"},
        "ocr": {
            "available": ocr_available(),
            "name": "Tesseract · русский и английский",
            "hint": OCR_INSTALL_HINT,
            "hint_info": component_hint_info("ocr"),
            "name_info": {"code": "engine_ocr_name", "parameters": {}},
        },
        "data": {"available": True, "name": "openpyxl + SQLite"},
        "media": {
            "available": bool(ffmpeg()),
            "name": "FFmpeg",
            "hint": component_hint("Аудио и видео — FFmpeg"),
            "hint_info": component_hint_info("media"),
        },
        "markup": {
            "available": bool(pandoc()),
            "name": "Pandoc + PyMuPDF Story",
            "hint": component_hint("Документы и разметка — Pandoc"),
            "hint_info": component_hint_info("markup"),
        },
        "ebooks": {
            "available": bool(calibre()),
            "name": "Calibre",
            "hint": component_hint("Электронные книги — Calibre"),
            "hint_info": component_hint_info("ebooks"),
        },
        "archives": {"available": True, "name": "py7zr + zipfile + tarfile"},
        **{
            family: {
                "available": bool(office) or ms_office(family),
                "name": "LibreOffice" if office else "Microsoft Office",
                "hint": "Установите LibreOffice и перезапустите приложение.",
                "hint_info": {"code": "hint_libreoffice", "parameters": {}},
            }
            for family in ("document", "spreadsheet", "presentation")
        },
    }
