"""Bounded isolated scan processing; the web process does not import OpenCV/NumPy."""

import json
import sys
import threading
from pathlib import Path

from domain.errors import ConversionError
from domain.scan_inputs import parse_data_url, validate_scan_content
from domain.scan_settings import ScanSettings as ScanSettings

from infrastructure.config import MAX_FILE_BYTES
from infrastructure.processes.runner import run
from infrastructure.storage.temporary_files import temporary_directory as TemporaryDirectory

_slots = threading.BoundedSemaphore(1)


def process(content, settings):
    validate_scan_content(content, max_file_bytes=MAX_FILE_BYTES)
    with _slots, TemporaryDirectory(prefix="forma-scan-") as folder:
        root = Path(folder)
        (root / "input.png").write_bytes(content)
        (root / "settings.json").write_text(settings.model_dump_json(), encoding="utf-8")
        command = (
            [sys.executable, "--scan-worker"]
            if getattr(sys, "frozen", False)
            else [sys.executable, "-m", "infrastructure.workers.scan"]
        )
        run([*command, str(root)], timeout=90, isolated=True)
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        if "error" in result:
            info = result.get("error_info") or {}
            raise ConversionError(result["error"], code=info.get("code"), parameters=info.get("parameters"))
        return result


def from_data_url(data, settings):
    # Compatibility convenience entrypoint; rules are shared with the service.
    return process(*parse_data_url(data, settings, max_file_bytes=MAX_FILE_BYTES))
