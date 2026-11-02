"""Run native input jobs against the frozen conversion subprocess, without HTTP uploads."""

import hashlib
import json
import os
import struct
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))

from forma_desktop.inputs import InputService  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from app.jobs import JobStore  # noqa: E402


def main():
    distribution = ROOT / "release/desktop/Forma"
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = []
    # Only child converters run frozen. Parent uses the same source classes as the build.
    sys.frozen = True
    sys._MEIPASS = str(distribution / "_internal")
    sys.executable = str(distribution / "Forma.exe")
    with TemporaryDirectory(prefix="local-frozen-", dir=scratch) as temporary:
        root = Path(temporary)
        os.environ["LOCALAPPDATA"] = str(root / "profile")
        os.environ["FORMA_STORAGE_DIR"] = str(root / "logs")
        store = JobStore(root / "jobs")
        inputs = InputService(store)
        try:
            def convert(path, target, options):
                selected = inputs.register([str(path)])
                assert not selected["errors"], selected
                identifier = selected["files"][0]["nativeId"]
                job = inputs.convert([identifier], target, options)
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    result = store.get(job["id"])
                    if result.status not in ("queued", "running"):
                        break
                    time.sleep(.1)
                assert result.status == "done", result.model_dump()
                assert result.local_input
                assert not (store.root / result.id / "input").exists()
                return result

            book = root / "Листы.XLSX"
            workbook = Workbook()
            workbook.active.title = "Продажи"
            workbook.active.append(["Москва; центр", 42])
            workbook.create_sheet("Расходы").append(["Связь", 7])
            workbook.save(book)
            result = convert(book, "csv", {"sheet_mode": "all", "csv_encoding": "cp1251",
                                           "csv_delimiter": ";"})
            assert len(result.outputs) == 2
            assert "Связь;7" in store.file_path(result.id, result.outputs[1]).read_text(encoding="cp1251")
            store.delete(result.id)
            assert book.exists()
            checks.append("frozen XLSX: all sheets, CP1251 and semicolon; original preserved after deletion")
            audio = root / "Большой.wav"
            length = 104 * 1024**2
            with audio.open("wb") as handle:
                handle.write(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", length + 36, b"WAVE", b"fmt ",
                                         16, 1, 1, 48000, 96000, 2, 16, b"data", length))
                handle.truncate(length + 44)
            with audio.open("rb") as handle:
                before = hashlib.file_digest(handle, "sha256").hexdigest()
            result = convert(audio, "flac", {})
            store.delete(result.id)
            with audio.open("rb") as handle:
                assert hashlib.file_digest(handle, "sha256").hexdigest() == before
            checks.append(
                "frozen FFmpeg: 104 MiB WAV directly to FLAC, no upload/copy; original SHA256 unchanged"
            )
        finally:
            store.close()
    report = ROOT / "docs/reports/1.2.5"
    report.mkdir(parents=True, exist_ok=True)
    (report / "native-files.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
