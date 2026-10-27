"""Isolated source server and generated fixtures for browser regression tests."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/backend"))

from forma_desktop.server import LocalServer  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from pypdf import PdfWriter  # noqa: E402

from app import config  # noqa: E402
from app.main import app  # noqa: E402


def main():
    scratch = Path(__file__).resolve().parents[1] / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="ui-", dir=scratch, ignore_cleanup_errors=True) as temporary:
        root = Path(temporary)
        config.DATA_DIR, config.STORAGE_DIR = root / "jobs", root
        Image.new("RGB", (96, 64), (60, 130, 180)).save(root / "photo.png")
        detail = Image.new("RGB", (1200, 900), "#e6eef4")
        drawing = ImageDraw.Draw(detail)
        for x in range(0, 1200, 10):
            drawing.line((x, 0, x, 900), fill=(x * 180 // 1200, 100, 180), width=3)
        drawing.rectangle((100, 150, 600, 600), fill="#f3b54a")
        drawing.ellipse((600, 220, 1050, 670), fill="#246f9c")
        detail.save(root / "detail.png")
        (root / "broken.png").write_bytes(b"broken")
        (root / "video.mp4").write_bytes(b"UI fixture; media encoding is covered by Python tests")
        writer = PdfWriter()
        for index in range(6):
            writer.add_blank_page(width=300 + index, height=200)
        with (root / "six.pdf").open("wb") as stream:
            writer.write(stream)
        server = LocalServer(app)
        server.start()
        try:
            print(json.dumps({"url": server.url, "fixtures": str(root)}), flush=True)
            sys.stdin.readline()
        finally:
            server.close()


if __name__ == "__main__":
    main()
