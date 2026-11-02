import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from PIL import Image

from app import ocr_worker
from app.pdf_text import analyze
from tests.fixtures.jobs import result_bytes, submit
from tests.fixtures.ocr_fixture import scan_image
from tests.fixtures.pdf_layout_fixture import layout_pdf


def test_mixed_document_reuses_single_text_analysis(tmp_path, monkeypatch):
    class Page:
        def __init__(self, text):
            self.text, self.calls = text, 0
            self.rect, self.first_annot = pymupdf.Rect(0, 0, 72, 72), None

        def get_text(self, **kwargs):
            self.calls += 1
            assert self.calls == 1
            return self.text

        def get_contents(self):
            return [1]

        def get_pixmap(self, **kwargs):
            return SimpleNamespace(pil_image=lambda: Image.new("RGB", (300, 300), "white"))

    class Recognizer:
        dpi = 300

        def __init__(self, *args):
            pass

        def paragraphs(self, image):
            return ["Recognized scan"]

        def close(self):
            pass

    monkeypatch.setattr(ocr_worker, "Recognizer", Recognizer)

    class Document(list):
        is_encrypted = False

    document = Document([Page("Digital text"), Page("")])
    analysis = analyze(document)
    output = tmp_path / "text.txt"
    result = ocr_worker.process_pdf(document, analysis, output, "txt", "eng")
    assert result["recognized_pages"] == 1
    assert "Digital text" in output.read_text() and "Recognized scan" in output.read_text()
    assert [page.calls for page in document] == [1, 1]


def test_text_only_pdf_does_not_import_ocr_or_word_dependencies(tmp_path):
    source, output = tmp_path / "layout.pdf", tmp_path / "text.txt"
    source.write_bytes(layout_pdf())
    script = (
        "import sys,json;from pathlib import Path;from app.pdf_text import convert;"
        "from app.models import Options;convert(Path(sys.argv[1]),Path(sys.argv[2]),'txt',Options());"
        "names=('tesserocr','pdf2docx','docxcompose','docx');"
        "print(json.dumps([name for name in names if name in sys.modules]))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, str(source), str(output)],
        cwd=Path(__file__).resolve().parents[2] / "src/backend",
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert json.loads(result.stdout) == []
    assert "Forma layout test" in output.read_text(encoding="utf-8")


@pytest.mark.parametrize("source_format", ["png", "pdf"])
def test_fast_ocr_is_explicit_and_recognizes_bilingual_text(client, source_format):
    content = scan_image()
    if source_format == "pdf":
        with Image.open(io.BytesIO(content)) as image:
            stream = io.BytesIO()
            image.save(stream, "PDF", resolution=150)
            content = stream.getvalue()
    job = submit(client, [("Scan." + source_format, content)], "txt", '{"ocr_profile":"fast"}')
    assert job["status"] == "done", job
    text = result_bytes(client, job).decode("utf-8")
    assert "Договор" in text and "English document" in text and "12345" in text
    assert any("Быстрый OCR" in warning for warning in job["warnings"])


def test_empty_pdf_page_does_not_need_ocr():
    with pymupdf.open(stream=layout_pdf()) as document:
        document.new_page()
        result = analyze(document)
    assert not any(result.scans)
    assert result.texts[-1] == ""
