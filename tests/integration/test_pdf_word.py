import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

from app.converters import pdf, pdf_word
from app.models import Options
from tests.fixtures.jobs import result_bytes, submit
from tests.fixtures.pdf_layout_fixture import layout_pdf


def test_layout_pdf_becomes_editable_word(client):
    job = submit(client, [("Таблица и изображение.pdf", layout_pdf())], "docx")
    assert job["status"] == "done", job
    document = Document(io.BytesIO(result_bytes(client, job)))
    assert len(document.inline_shapes) >= 1
    table = next(table for table in document.tables if "Product" in table.cell(0, 0).text)
    assert [[cell.text for cell in row.cells] for row in table.rows] == [
        ["Product", "Count", "Total"], ["Conversion", "2", "120"], ["Support", "1", "60"],
    ]
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "Forma layout test" in text and "Landscape page" in text
    title = next(paragraph for paragraph in document.paragraphs if "Forma layout test" in paragraph.text)
    assert any(run.bold and run.font.size and run.font.size.pt >= 20 for run in title.runs)
    assert abs(document.sections[0].page_width.pt - 595) < 2
    assert abs(document.sections[0].page_height.pt - 842) < 2
    assert abs(document.sections[-1].page_width.pt - 842) < 2
    assert abs(document.sections[-1].page_height.pt - 595) < 2
    assert "таблицы" in " ".join(job["warnings"])


def test_word_workers_are_isolated(tmp_path):
    source = tmp_path / "input.pdf"
    source.write_bytes(layout_pdf())
    destinations = [tmp_path / f"result-{index}.docx" for index in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda output: pdf.convert(source, output, "docx", Options()), destinations))
    for output, result in zip(destinations, results, strict=True):
        assert result == [output]
        assert Document(output).tables


@pytest.mark.parametrize("target", ["txt", "docx"])
def test_scan_still_requires_ocr(client, png, target):
    image = submit(client, [("Скан.png", png)], "pdf")
    job = submit(client, [("Скан.pdf", result_bytes(client, image))], target)
    assert job["status"] == "failed"
    assert "OCR" in job["error"]


def test_password_protected_word_export(client):
    writer = PdfWriter(io.BytesIO(layout_pdf()))
    writer.encrypt("secret")
    buffer = io.BytesIO()
    writer.write(buffer)
    job = submit(client, [("Защищённый.pdf", buffer.getvalue())], "docx")
    assert job["status"] == "failed"
    assert "парол" in job["error"]


def test_pdf_with_empty_user_password(client):
    writer = PdfWriter(io.BytesIO(layout_pdf()))
    writer.encrypt("", owner_password="owner")
    buffer = io.BytesIO()
    writer.write(buffer)
    job = submit(client, [("Без пароля открытия.pdf", buffer.getvalue())], "docx")
    assert job["status"] == "done", job
    assert Document(io.BytesIO(result_bytes(client, job))).tables


def test_frozen_pdf_word_worker_command(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "Forma.exe")
    source, output = tmp_path / "a.pdf", tmp_path / "a.docx"
    assert pdf_word.worker_command(source, output) == [
        "Forma.exe", "--pdf-word-worker", str(source), str(output),
    ]


def test_source_pdf_word_worker_command(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    command = pdf_word.worker_command(Path("a.pdf"), Path("a.docx"))
    assert command[:4] == [
        sys.executable, "-m", "infrastructure.workers.pdf_word", str(Path("a.pdf").resolve())
    ]
