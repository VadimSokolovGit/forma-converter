import io
import sys

import pymupdf
import pytest
from docx import Document
from PIL import Image

from app.converters.ocr import worker_command
from app.models import Options
from app.ocr_resources import available, tessdata_dir
from tests.fixtures.jobs import result_bytes, submit
from tests.fixtures.ocr_fixture import scan_image
from tests.fixtures.pdf_layout_fixture import layout_pdf


def scan_pdf() -> bytes:
    with Image.open(io.BytesIO(scan_image())) as image:
        buffer = io.BytesIO()
        image.save(buffer, "PDF", resolution=150)
        return buffer.getvalue()


def extracted(content, target):
    if target == "txt":
        return content.decode("utf-8")
    return "\n".join(paragraph.text for paragraph in Document(io.BytesIO(content)).paragraphs)


@pytest.mark.parametrize("source", ["png", "pdf"])
@pytest.mark.parametrize("target", ["txt", "docx"])
def test_real_bilingual_ocr(client, source, target):
    content = scan_image() if source == "png" else scan_pdf()
    job = submit(client, [(f"Скан.{source}", content)], target)
    assert job["status"] == "done", job
    text = extracted(result_bytes(client, job), target)
    assert "Проверка" in text and "Договор" in text and "12345" in text
    assert "English document" in text and "67890" in text
    assert "OCR" in " ".join(job["warnings"])


def test_mixed_pdf_preserves_digital_layout_and_scan(client):
    with pymupdf.open(stream=layout_pdf()) as pdf:
        page = pdf.new_page(pno=1, width=595, height=842)
        page.insert_image(page.rect, stream=scan_image())
        source = pdf.tobytes()
    job = submit(client, [("Смешанный.pdf", source)], "docx")
    assert job["status"] == "done", job
    document = Document(io.BytesIO(result_bytes(client, job)))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert text.index("Forma layout test") < text.index("Проверка") < text.index("Landscape page")
    assert document.tables and document.inline_shapes
    assert "Product" in document.tables[0].cell(0, 0).text
    assert abs(document.sections[-1].page_width.pt - 842) < 2


def test_force_ocr_existing_text_layer(client):
    job = submit(client, [("Текст.pdf", layout_pdf())], "txt", '{"ocr_mode":"always","ocr_language":"eng"}')
    assert job["status"] == "done", job
    assert "Landscape" in result_bytes(client, job).decode("utf-8")


def test_multipage_tiff_ocr(client):
    with Image.open(io.BytesIO(scan_image())) as first:
        second = first.copy()
        buffer = io.BytesIO()
        first.save(buffer, "TIFF", save_all=True, append_images=[second])
        second.close()
    job = submit(client, [("Две страницы.tiff", buffer.getvalue())], "txt")
    assert job["status"] == "done", job
    text = result_bytes(client, job).decode("utf-8")
    assert text.count("Договор") == 2
    assert "\f" in text


def test_disabled_ocr_reports_how_to_enable(client):
    job = submit(client, [("Скан.pdf", scan_pdf())], "docx", '{"ocr_mode":"off"}')
    assert job["status"] == "failed"
    assert "OCR" in job["error"]


def test_invalid_ocr_options_rejected(client):
    response = client.post(
        "/api/jobs", files={"files": ("Фото.png", scan_image())},
        data={"target": "txt", "options": '{"ocr_language":"../../other"}'},
    )
    assert response.status_code == 422


def test_ocr_assets_and_frozen_command(monkeypatch, tmp_path):
    assert available()
    assert (tessdata_dir() / "rus.traineddata").is_file()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    command = worker_command(tmp_path / "a.png", tmp_path / "a.docx", "docx", Options())
    assert command[1] == "--ocr-worker"
    assert command[-3:] == ["docx", "rus+eng", "auto"]
