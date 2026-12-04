"""Проверка работающего Forma.exe через его реальный API, без импорта серверного кода.

Запуск: python tests/integration/frozen/smoke_desktop.py storage/desktop-frozen-check/runtime.json
Требует тестовые зависимости; не входит в portable-сборку.
"""

import io
import json
import math
import struct
import sys
import time
import wave
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

# Добавляем корень только для генератора тестового PDF; серверный код не импортируется.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.fixtures.ocr_fixture import scan_image  # noqa: E402
from tests.fixtures.pdf_layout_fixture import layout_pdf  # noqa: E402


def run(runtime_file: Path) -> dict:
    runtime = json.loads(runtime_file.read_text(encoding="utf-8"))
    assert runtime["frozen"], "Для этой проверки нужен собранный exe, а не исходная версия."
    assert urlsplit(runtime["url"]).hostname == "127.0.0.1"
    passed = []
    with httpx.Client(base_url=runtime["url"], timeout=60) as client:
        for asset in ("/", "/shared/styles/app.css", "/shared/styles/tokens.css", "/app.js", "/docs"):
            client.get(asset).raise_for_status()
        passed.append("bundled frontend resources")

        def convert(name: str, content: bytes, target: str):
            response = client.post("/api/jobs", files={"files": (name, content)}, data={"target": target})
            response.raise_for_status()
            identifier = response.json()["id"]
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{identifier}").json()
                if job["status"] in ("done", "failed"):
                    break
                time.sleep(0.1)
            assert job["status"] == "done", job
            item = job["outputs"][0]
            result = client.get(f"/api/jobs/{identifier}/files/{item['id']}")
            result.raise_for_status()
            return result.content

        image = io.BytesIO()
        Image.new("RGB", (80, 60), "#9582e3").save(image, "PNG")
        inspection = client.post("/api/inspect", files={"file": ("Без расширения", image.getvalue())})
        assert inspection.json()["extension"] == "png"
        pdf = convert("Без расширения", image.getvalue(), "pdf")
        assert len(PdfReader(io.BytesIO(pdf)).pages) == 1
        passed.append("extensionless PNG to PDF (bundled Pillow and filetype)")
        rendered = convert("Страница.pdf", pdf, "png")
        with Image.open(io.BytesIO(rendered)) as decoded:
            assert decoded.width > 0
        passed.append("PDF rendering (bundled PDFium)")

        word = convert("Таблица и изображение.pdf", layout_pdf(), "docx")
        restored = Document(io.BytesIO(word))
        assert restored.tables and restored.inline_shapes
        assert "Product" in restored.tables[0].cell(0, 0).text
        assert abs(restored.sections[-1].page_width.pt - 842) < 2
        runtime_file.with_name("layout-result.docx").write_bytes(word)
        passed.append("PDF to editable DOCX: tables, images, page sizes (bundled pdf2docx worker)")

        photo = scan_image()
        text = convert("Фото.png", photo, "txt").decode("utf-8")
        assert "Проверка" in text and "English document" in text and "12345" in text
        passed.append("Bilingual photo OCR to TXT (bundled Tesseract + rus/eng models)")
        scanned = io.BytesIO()
        with Image.open(io.BytesIO(photo)) as image:
            image.save(scanned, "PDF", resolution=150)
        word_scan = convert("Скан.pdf", scanned.getvalue(), "docx")
        editable_scan = Document(io.BytesIO(word_scan))
        assert "Договор" in " ".join(paragraph.text for paragraph in editable_scan.paragraphs)
        assert not editable_scan.inline_shapes
        runtime_file.with_name("ocr-result.docx").write_bytes(word_scan)
        passed.append("Scanned PDF to editable Word without a page screenshot")

        xlsx = convert("Данные.csv", "Имя,Число\nАнна,42\n".encode("utf-8-sig"), "xlsx")
        workbook = load_workbook(io.BytesIO(xlsx))
        assert workbook.active["A2"].value == "Анна"
        workbook.close()
        passed.append("CSV to XLSX (bundled openpyxl)")

        sound = io.BytesIO()
        with wave.open(sound, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(16000)
            writer.writeframes(
                b"".join(
                    struct.pack("<h", int(7000 * math.sin(i * 440 * math.tau / 16000))) for i in range(8000)
                )
            )
        mp3 = convert("Звук.wav", sound.getvalue(), "mp3")
        decoded_sound = convert("Звук.mp3", mp3, "wav")
        with wave.open(io.BytesIO(decoded_sound)) as reader:
            assert reader.getnframes() > 0
        passed.append("WAV to MP3 to WAV (bundled FFmpeg)")

        engines = client.get("/api/formats").json()["engines"]
        if engines["document"]["available"]:
            document = Document()
            document.add_paragraph("Проверка Forma Desktop")
            buffer = io.BytesIO()
            document.save(buffer)
            office_pdf = convert("Документ.docx", buffer.getvalue(), "pdf")
            text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(office_pdf)).pages)
            assert "Проверка" in text
            passed.append("DOCX to PDF (Office worker started by Forma.exe)")
            word_roundtrip = Document(io.BytesIO(convert("Кириллица.pdf", office_pdf, "docx")))
            assert "Проверка" in " ".join(paragraph.text for paragraph in word_roundtrip.paragraphs)
            passed.append("Cyrillic text preserved in PDF to Word")
        else:
            passed.append("Office engine missing: correctly reported as unavailable")
    report = {"pid": runtime["pid"], "frozen": True, "passed": passed}
    runtime_file.with_name("smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), ensure_ascii=False, indent=2))
