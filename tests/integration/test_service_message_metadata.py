"""Coded service rejections preserve HTTP and conversion failure contracts."""

import io
import json
import zipfile

import pytest
from pypdf import PdfWriter

from app.errors import ConversionError
from app.job_status import validate_transition
from app.jobs import JobStore
from app.timeouts import ProgressWatchdog
from tests.fixtures.jobs import submit


def test_unsafe_archive_keeps_identity_in_listing_and_failed_job(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../Настройки.txt", "unsafe")
    listing = client.post("/api/archive/contents", files={"file": ("Настройки.zip", buffer.getvalue())})
    assert listing.status_code == 400
    info = {"code": "archive_unsafe_path", "parameters": {}}
    assert listing.json()["error_info"] == info
    job = submit(client, [("Настройки.zip", buffer.getvalue())], "zip", json.dumps({"operation": "extract"}))
    assert job["status"] == "failed"
    assert job["error_info"] == job["failures"][0]["message_info"] == info
    assert job["error"] == listing.json()["detail"]
    assert job["error_code"] == "conversion_failed"


def test_preview_and_profile_conflicts_keep_status_and_safe_codes(client, tmp_path):
    from app.presets import PresetStore

    pdf = io.BytesIO()
    with PdfWriter() as writer:
        writer.add_blank_page(width=144, height=144)
        writer.write(pdf)
    response = client.post("/api/preview?page=9", files={"file": ("Настройки.pdf", pdf.getvalue())})
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Такой страницы в PDF нет.",
        "error_info": {"code": "preview_page_missing", "parameters": {}},
    }
    client.app.state.presets = PresetStore(tmp_path / "preferences")
    value = {"name": "Настройки", "target": "jpg", "options": {}}
    assert client.post("/api/presets", json=value).status_code == 201
    conflict = client.post("/api/presets", json=value)
    assert conflict.status_code == 409
    assert conflict.json()["error_info"]["code"] == "preset_name_exists"


def test_closed_queue_transition_and_watchdog_are_explicit(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "jobs")
    store.close()
    with pytest.raises(ConversionError) as error:
        store.reserve()
    assert error.value.code == "queue_closing"
    with pytest.raises(ConversionError) as error:
        validate_transition("done", "running")
    assert error.value.error_info == {
        "code": "job_transition_invalid",
        "parameters": {"previous": "done", "requested": "running"},
    }
    now = [0]
    monkeypatch.setattr("app.timeouts.time.monotonic", lambda: now[0])
    watchdog = ProgressWatchdog(idle=1)
    now[0] = 2
    with pytest.raises(ConversionError) as error:
        watchdog.check()
    assert error.value.code == "progress_stalled"
