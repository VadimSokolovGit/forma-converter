"""Bounded isolated scan processing; the web process does not import OpenCV/NumPy."""

import base64
import binascii
import json
import sys
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.config import MAX_FILE_BYTES
from app.converters.process import run
from app.errors import ConversionError
from app.temporary_files import temporary_directory as TemporaryDirectory

_slots = threading.BoundedSemaphore(1)


class ScanSettings(BaseModel):
    auto_deskew: bool = True
    angle: float = Field(default=0, ge=-15, le=15)
    crop_margins: bool = False
    remove_shadows: bool = True
    contrast: bool = True
    mode: Literal["color", "gray", "bw"] = "color"


def process(content, settings):
    if not content or len(content) > MAX_FILE_BYTES:
        raise ConversionError("Для обработки скана выберите изображение до 100 МБ.", code="scan_bytes")
    with _slots, TemporaryDirectory(prefix="forma-scan-") as folder:
        root = Path(folder)
        (root / "input.png").write_bytes(content)
        (root / "settings.json").write_text(settings.model_dump_json(), encoding="utf-8")
        command = (
            [sys.executable, "--scan-worker"]
            if getattr(sys, "frozen", False)
            else [sys.executable, "-m", "app.scan_worker"]
        )
        run([*command, str(root)], timeout=90, isolated=True)
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        if "error" in result:
            info = result.get("error_info") or {}
            raise ConversionError(result["error"], code=info.get("code"), parameters=info.get("parameters"))
        return result


def from_data_url(data, settings):
    if (
        not isinstance(data, str)
        or not data.startswith("data:image/png;base64,")
        or len(data) > MAX_FILE_BYTES * 4 // 3 + 100
    ):
        raise ConversionError("Некорректное изображение скана.", code="scan_invalid")
    try:
        content = base64.b64decode(data.split(",", 1)[1], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ConversionError("Некорректное изображение скана.", code="scan_invalid") from exc
    return process(content, ScanSettings.model_validate(settings))
