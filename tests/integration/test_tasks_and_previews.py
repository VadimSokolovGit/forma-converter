import base64
import io
import sys
import threading
import time

import pytest
from PIL import Image
from pypdf import PdfWriter

from app.converters import worker
from app.converters.process import run
from app.errors import ConversionError
from app.execution import Cancelled, check_cancelled, task_context
from app.jobs import JobStore
from tests.fixtures.jobs import result_bytes, submit, wait_job
from tests.fixtures.pdf_layout_fixture import layout_pdf


def wait_for(predicate, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.03)
    pytest.fail("Ожидаемое состояние не наступило")


def test_preview_pdf_and_image_without_retaining_upload(client, png):
    response = client.post("/api/preview", files={"file": ("Документ.pdf", layout_pdf())})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["page_count"] == 2 and len(data["pages"]) == 2
    for page in data["pages"]:
        with Image.open(io.BytesIO(base64.b64decode(page["image"].split(",")[1]))) as image:
            assert image.width <= 800 and image.height <= 1100
    data = client.post("/api/preview", files={"file": ("Фото.png", png)}).json()
    assert data["pages"][0]["width"] == 96 and data["size"] == len(png)
    assert not list(client.app.state.store.root.iterdir())


def test_preview_protected_and_invalid_files(client):
    writer = PdfWriter(io.BytesIO(layout_pdf()))
    writer.encrypt("secret")
    buffer = io.BytesIO()
    writer.write(buffer)
    for name, content in [("Пароль.pdf", buffer.getvalue()), ("Сломан.png", b"invalid")]:
        result = client.post("/api/preview", files={"file": (name, content)})
        assert result.status_code == 400, result.text
    assert client.post("/api/preview", files={"file": ("x.txt", b"text")}).status_code == 415


def test_output_preview_and_before_after_sizes(client, png):
    job = submit(client, [("Фото.png", png)], "pdf")
    assert job["status"] == "done", job
    assert job["input_size"] == len(png)
    assert job["output_size"] == len(result_bytes(client, job))
    assert job["started_at"] <= job["finished_at"]
    result = client.get(f"/api/jobs/{job['id']}/files/0000/preview")
    assert result.status_code == 200 and result.json()["page_count"] == 1
    assert client.get(f"/api/jobs/{job['id']}/files/../../preview").status_code == 404


def test_queued_and_running_cancel_then_retry(client, png, monkeypatch):
    gate = threading.Event()
    started = []
    original = worker.convert_many

    def blocked(*arguments):
        started.append(1)
        while not gate.wait(0.03):
            check_cancelled()
        return original(*arguments)

    monkeypatch.setattr(worker, "convert_many", blocked)

    def enqueue():
        return client.post("/api/jobs", files={"files": ("Фото.png", png)}, data={"target": "jpg"}).json()[
            "id"
        ]

    try:
        first, second = enqueue(), enqueue()
        wait_for(lambda: len(started) == 2)
        queued = enqueue()
        assert client.get(f"/api/jobs/{queued}").json()["queue_position"] == 1
        assert client.post(f"/api/jobs/{queued}/cancel").json()["status"] == "cancelled"
        assert client.post(f"/api/jobs/{first}/cancel").status_code == 200
        assert wait_job(client, first)["status"] == "cancelled"
        assert not (client.app.state.store.root / first / "output").exists()
        gate.set()
        retried = client.post(f"/api/jobs/{queued}/retry")
        assert retried.status_code == 202
        assert wait_job(client, retried.json()["id"])["status"] == "done"
        assert wait_job(client, second)["status"] == "done"
    finally:
        gate.set()


def test_failed_job_retry_keeps_options_and_uses_new_id(client, png, monkeypatch):
    original = worker.convert_many
    calls = []

    def fail_once(*arguments):
        calls.append(1)
        if len(calls) == 1:
            raise ConversionError("Не удалось запустить движок конвертации.", code="engine_start_failed")
        return original(*arguments)

    monkeypatch.setattr(worker, "convert_many", fail_once)
    job = submit(client, [("Фото.png", png)], "jpg", '{"quality":77,"max_side":32}')
    assert job["status"] == "failed" and job["retry_available"]
    assert job["error_code"] == "engine_missing" and job["error_action"]
    retry = client.post(f"/api/jobs/{job['id']}/retry").json()
    assert retry["id"] != job["id"] and retry["retry_of"] == job["id"]
    result = wait_job(client, retry["id"])
    assert result["status"] == "done" and result["options"]["quality"] == 77
    with Image.open(io.BytesIO(result_bytes(client, result))) as image:
        assert max(image.size) == 32


def test_retry_survives_restart(client):
    job = submit(client, [("bad.png", b"bad")], "pdf")
    store = client.app.state.store
    store.close()
    recovered = JobStore(store.root)
    try:
        assert recovered.get(job["id"]).retry_available
        assert recovered.get(job["id"]).options.quality == 90
    finally:
        recovered.close()


def test_retry_cache_quota(client, png, monkeypatch):
    monkeypatch.setattr("app.job_history.MAX_RETRY_BYTES", 1)
    monkeypatch.setattr(worker, "convert_many", lambda *args: (_ for _ in ()).throw(ConversionError("Сбой")))
    job = submit(client, [("Фото.png", png)], "pdf")
    assert not job["retry_available"]
    assert not (client.app.state.store.root / job["id"] / "input").exists()
    assert client.post(f"/api/jobs/{job['id']}/retry").status_code == 409


def test_cancel_stops_real_process_and_its_child(tmp_path):
    ready, marker = tmp_path / "ready", tmp_path / "should-not-appear"
    script = tmp_path / "tree.py"
    child = (
        f"import time; from pathlib import Path; time.sleep(3); Path({str(marker)!r}).write_text('orphan')"
    )
    script.write_text(
        "import subprocess,sys,time\nfrom pathlib import Path\n"
        f"subprocess.Popen([sys.executable,'-c',{child!r}])\nPath({str(ready)!r}).write_text('ready')\ntime.sleep(30)\n",
        encoding="utf-8",
    )
    event, cancelled = threading.Event(), []

    def execute():
        with task_context(event):
            try:
                run([sys.executable, str(script)], isolated=True, timeout=15)
            except Cancelled:
                cancelled.append(True)

    thread = threading.Thread(target=execute)
    thread.start()
    try:
        wait_for(ready.exists)
        event.set()
        thread.join(5)
        assert not thread.is_alive() and cancelled
        time.sleep(3.2)
        assert not marker.exists()
    finally:
        event.set()
        thread.join(15)
