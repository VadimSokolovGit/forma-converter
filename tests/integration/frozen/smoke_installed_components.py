"""Exercise files extracted by the isolated installer, through the real frozen worker."""

import argparse
import hashlib
import json
import os
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))
sys.path.insert(0, str(ROOT))

from app.converters import worker  # noqa: E402
from app.models import Options  # noqa: E402
from tests.fixtures.ocr_fixture import scan_image  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--mode", choices=("core", "full"), required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    folder = args.folder.resolve()
    layout = json.loads((ROOT / "storage/build/installer/files.json").read_text("utf-8"))
    checks = []
    for component, data in layout.items():
        for entry in data["files"]:
            path = folder / entry["path"]
            expected = args.mode == "full" or component == "core"
            assert path.is_file() == expected, (component, path, expected)
            if expected:
                original = ROOT / "release/desktop/Forma" / entry["path"]
                with path.open("rb") as a, original.open("rb") as b:
                    assert (
                        hashlib.file_digest(a, "sha256").digest() == hashlib.file_digest(b, "sha256").digest()
                    )
    checks.append("Every selected file matches the distribution; unselected files are absent")
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="installed-components-", dir=scratch) as temporary:
        root = Path(temporary)
        os.environ["LOCALAPPDATA"] = str(root / "user")
        os.environ["FORMA_STORAGE_DIR"] = str(root / "profile")
        os.environ["CALIBRE_CONFIG_DIRECTORY"] = str(root / "calibre-profile")
        os.environ["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
        for variable in (
            "PANDOC_PATH",
            "PYPANDOC_PANDOC",
            "FFMPEG_PATH",
            "IMAGEIO_FFMPEG_EXE",
            "CALIBRE_PATH",
            "FORMA_TESSDATA_DIR",
        ):
            os.environ.pop(variable, None)
        sys.frozen, sys.executable = True, str(folder / "Forma.exe")
        image = root / "photo.png"
        Image.new("RGB", (96, 64), "navy").save(image)
        table = root / "table.csv"
        table.write_text("a,b\n1,2\n", encoding="utf-8")
        scan = root / "scan.png"
        scan.write_bytes(scan_image())
        markup = root / "document.md"
        markup.write_text("# Example\n\nOffline conversion.\n", encoding="utf-8")
        book = root / "book.html"
        book.write_text("<h1>Example</h1><p>Offline ebook conversion.</p>", encoding="utf-8")
        sound = root / "sound.wav"
        with wave.open(str(sound), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(b"\0\0" * 8000)

        def convert(source, target):
            output = root / "output" / f"{source.stem}.{target}"
            output.parent.mkdir(exist_ok=True)
            result = worker.convert(source, output, target, Options(), lambda _: None)
            assert result and result[0].stat().st_size > 0
            return result[0]

        assert convert(image, "jpg").read_bytes().startswith(b"\xff\xd8")
        assert convert(image, "pdf").read_bytes().startswith(b"%PDF-")
        assert json.loads(convert(table, "json").read_text("utf-8")) == [["a", "b"], ["1", "2"]]
        checks.append("Actual frozen PNG/JPEG, PNG/PDF and CSV/JSON conversions")
        database = convert(table, "sqlite")
        restored = root / "restored"
        restored.mkdir()
        rows = worker.convert(database, restored / 'table.json', 'json', Options(), lambda _: None)
        assert json.loads(rows[0].read_text('utf-8')) == [["a", "b"], ["1", "2"]]
        assert 'edit-input-files' in (folder / '_internal/frontend/index.html').read_text('utf-8')
        checks.append("Actual frozen SQLite roundtrip and image editor assets")
        optional = ((scan, "txt"), (sound, "mp3"), (markup, "html"), (book, "mobi"))
        for source, target in optional:
            if args.mode == "core":
                try:
                    convert(source, target)
                except worker.WorkerError as error:
                    assert error.failure["code"] == "engine_missing", error.failure
                    assert "Установите компонент" in error.failure["message"], error.failure
                else:
                    raise AssertionError(f"Optional engine unexpectedly present: {target}")
            else:
                result = convert(source, target)
                if target == "txt":
                    assert "Договор" in result.read_text("utf-8")
        checks.append(
            "Missing optional engines point to the same installer"
            if args.mode == "core"
            else "Actual Russian OCR, FFmpeg WAV/MP3, Pandoc MD/HTML and Calibre HTML/MOBI"
        )
    report = dict(passed=True, mode=args.mode, checks=checks)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
