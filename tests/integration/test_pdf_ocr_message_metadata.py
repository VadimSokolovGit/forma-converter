"""PDF/OCR identities survive both worker paths without changing safe legacy messages."""

import io
import json

import pytest
from pypdf import PdfWriter

from app import ocr_worker
from app.converters import ocr
from app.converters.worker import WorkerError
from app.errors import ConversionError
from app.models import Options
from tests.fixtures.jobs import submit


def test_real_encrypted_pdf_preserves_failure_category_and_message_identity(client):
    buffer = io.BytesIO()
    with PdfWriter() as writer:
        writer.add_blank_page(width=144, height=144)
        writer.encrypt("secret")
        writer.write(buffer)
    job = submit(client, [("Настройки.pdf", buffer.getvalue())], "png")
    assert job["status"] == "failed"
    assert job["error_code"] == "password_protected"
    assert job["error_info"] == {"code": "pdf_password", "parameters": {}}
    assert job["failures"][0]["message_info"] == job["error_info"]


@pytest.mark.parametrize("inline", [False, True])
def test_ocr_status_identity_survives_inline_and_process_adapter(tmp_path, monkeypatch, inline):
    source, output = tmp_path / "Настройки.png", tmp_path / "result.txt"
    source.write_bytes(b"unused: validation rejects the target before reading the file")
    monkeypatch.setattr(ocr, "available", lambda: True)
    if inline:
        monkeypatch.setenv("FORMA_CONVERSION_WORKER", "1")
    else:
        monkeypatch.delenv("FORMA_CONVERSION_WORKER", raising=False)

        def external(*args, **kwargs):
            assert ocr_worker.main(str(source), str(output), "invalid-target", "eng", "auto") == 1
            raise ConversionError("legacy process error", code="engine_process_failed")

        monkeypatch.setattr(ocr, "run", external)
    with pytest.raises(ConversionError) as error:
        ocr.convert(source, output, "invalid-target", Options())
    assert str(error.value) == "Недопустимый формат, язык или режим OCR."
    assert error.value.error_info == {"code": "ocr_options_invalid", "parameters": {}}
    assert not output.with_suffix(".txt.ocr.json").exists()


def test_unexpected_ocr_failure_keeps_safe_status_text(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("private process detail")

    monkeypatch.setattr(ocr_worker, "process", fail)
    output = tmp_path / "result.txt"
    assert ocr_worker.main(str(tmp_path / "source.png"), str(output), "txt", "eng", "auto") == 1
    result = json.loads(output.with_suffix(".txt.ocr.json").read_text(encoding="utf-8"))
    assert result == {
        "error": "OCR не смог обработать файл. Проверьте скан.",
        "error_info": {"code": "ocr_scan_failed", "parameters": {}},
    }


def test_worker_error_retains_specific_info_and_legacy_category():
    failure = {
        "message": "legacy",
        "action": "legacy advice",
        "code": "password_protected",
        "message_info": {"code": "pdf_password", "parameters": {}},
    }
    error = WorkerError(failure)
    assert error.error_info == failure["message_info"]
    assert error.failure["code"] == "password_protected"
    assert str(error) == "legacy"
