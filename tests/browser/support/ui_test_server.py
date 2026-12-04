"""Isolated source server and generated fixtures for browser regression tests."""

import json
import sqlite3
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src/backend"))

from forma_desktop.server import LocalServer
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter

from app import config
from app.main import app


def main():
    scratch = Path(__file__).resolve().parents[3] / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(
        prefix="ui-", dir=scratch, ignore_cleanup_errors=True
    ) as temporary:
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
        workbook = Workbook()
        workbook.active.title = "Настройки"
        workbook.active.append(["name", "value"])
        workbook.create_sheet("Готово").append(["second", "sheet"])
        workbook.save(root / "worksheets.xlsx")
        workbook.close()
        for name in ('catalog.sqlite', 'second.db'):
            with sqlite3.connect(root / name) as database:
                database.execute('CREATE TABLE products (id INTEGER, name TEXT)')
                database.execute('INSERT INTO products VALUES (?,?)', (1, '<img src=x onerror=alert(1)>'))
                database.execute('CREATE TABLE "Заказы" ("Код" INTEGER, "Название" TEXT)')
                database.execute('INSERT INTO "Заказы" VALUES (?,?)', (2**60 + 1, 'Тест'))
                database.execute('CREATE TABLE "Пустая" (value TEXT)')
            database.close()
        (root / "video.mp4").write_bytes(
            b"UI fixture; media encoding is covered by Python tests"
        )
        writer = PdfWriter()
        for index in range(6):
            writer.add_blank_page(width=300 + index, height=200)
        with (root / "six.pdf").open("wb") as stream:
            writer.write(stream)
        import pymupdf

        with pymupdf.open() as crop_document:
            for index in range(6):
                page = crop_document.new_page(width=300 + index, height=200)
                page.draw_rect((0,0,300+index,200),color=None,fill=(.9,.95,1))
                page.draw_rect((45,35,250,160),color=None,fill=(.2,.45,.7))
                page.insert_text((70,90),f'PDF crop {index+1}',fontsize=18,color=(1,1,1))
            crop_document.save(root / 'crop.pdf')
        with zipfile.ZipFile(root / "archive.zip", "w") as archive:
            archive.writestr("docs/", b"")
            archive.writestr("docs/a.txt", b"alpha")
            archive.writestr("docs/b.txt", b"beta")
            archive.writestr("other.txt", b"other")
        scan = Image.new("RGB", (1000, 800), "white")
        pen = ImageDraw.Draw(scan)
        font = ImageFont.truetype("arial.ttf", 36)
        for index, text in enumerate(
            [
                "DOCUMENT SCAN TEST",
                "Invoice number 12345",
                "Total amount 67890",
                "Readable text for OCR",
                "Quality control sample",
            ]
        ):
            pen.text((120, 180 + index * 80), text, fill="black", font=font)
        scan.rotate(4, expand=True, fillcolor="white").save(root / "scan.png")
        server = LocalServer(app)
        server.start()
        try:
            print(json.dumps({"url": server.url, "fixtures": str(root)}), flush=True)
            sys.stdin.readline()
        finally:
            server.close()


if __name__ == "__main__":
    main()
