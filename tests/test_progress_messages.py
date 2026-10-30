"""Real converter work emits explicit progress identities and unchanged legacy text."""

import json

from pypdf import PdfWriter

from app import execution
from app.converters import pdf
from app.models import Options


def test_pdf_page_progress_serializes_real_page_numbers(tmp_path, monkeypatch):
    source = tmp_path / "Настройки.pdf"
    with PdfWriter() as writer:
        for _ in range(2):
            writer.add_blank_page(width=144, height=144)
        writer.write(source)
    progress_file = tmp_path / "progress.json"
    monkeypatch.setenv("FORMA_PROGRESS_FILE", str(progress_file))
    monkeypatch.setenv("FORMA_PROGRESS_INDEX", "0")
    updates = []

    def capture(*args, **kwargs):
        execution.report(*args, **kwargs)
        updates.append(json.loads(progress_file.read_text(encoding="utf-8")))

    monkeypatch.setattr(pdf, "report", capture)
    outputs = pdf.convert(source, tmp_path / "result.png", "png", Options(dpi=72))
    assert len(outputs) == 2
    assert all(path.is_file() for path in outputs)
    assert [item["message_info"]["code"] for item in updates] == [
        "progress_pdf_page", "progress_pdf_pages_done",
        "progress_pdf_page", "progress_pdf_pages_done",
    ]
    assert [item["message_info"]["parameters"] for item in updates] == [
        {"page": 1, "total": 2}, {"page": 1, "total": 2},
        {"page": 2, "total": 2}, {"page": 2, "total": 2},
    ]
    assert updates[-1]["detail"] == "Готово страниц: 2/2"
    assert execution.progress_snapshot()[0]["message_info"] == updates[-1]["message_info"]
