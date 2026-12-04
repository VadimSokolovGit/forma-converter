import json
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from app import execution
from app.converters import worker
from app.execution import check_cancelled
from app.jobs import JobStore
from app.media_progress import MediaEstimate
from app.models import Options
from tests.fixtures.jobs import submit, wait_job


def test_stable_eta_requires_time_and_samples_and_expires_on_stall(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("app.media_progress.time.monotonic", lambda: now[0])
    estimate = MediaEstimate()
    for second in range(1, 8):
        now[0] = second
        assert estimate.observe(second * 2, 120) is None
    now[0] = 8
    assert estimate.observe(16, 120) == pytest.approx(52)
    now[0] = 8.15
    assert estimate.observe(16, 120) == pytest.approx(52)
    now[0] = 11
    assert estimate.observe(16, 120) is None
    assert estimate.observe(0, 120) is None
    now[0] = 12
    assert estimate.observe(2, 120) is None


def test_eta_hidden_for_unknown_duration_variable_speed_and_finalization(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("app.media_progress.time.monotonic", lambda: now[0])
    estimate = MediaEstimate()
    processed = 0
    for second in range(1, 14):
        now[0] = second
        processed += 1 if second % 2 else 10
        assert estimate.observe(processed, 200) is None
    assert estimate.observe(processed + 1, None) is None
    assert estimate.observe(199, 200) is None


def test_progress_snapshot_contains_fast_completed_and_failed_inputs(tmp_path, monkeypatch):
    path = tmp_path / "progress.json"
    monkeypatch.setenv("FORMA_PROGRESS_FILE", str(path))
    monkeypatch.setenv("FORMA_PROGRESS_INDEX", "0")
    execution.report(0, "read", state="running")
    execution.report(1, "prepared", state="converted", output_size=123)
    monkeypatch.setenv("FORMA_PROGRESS_INDEX", "1")
    execution.report(0, "read", state="running")
    execution.report(
        1, "bad", state="failed", failure={"message": "bad", "action": "retry", "code": "invalid"}
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert [item["state"] for item in payload["files"]] == ["converted", "failed"]
    assert payload["files"][0]["output_size"] == 123
    assert payload["files"][0]["started_at"] <= payload["files"][0]["finished_at"]


def test_raw_progress_clears_previous_message_identity(tmp_path, monkeypatch):
    path = tmp_path / "progress.json"
    monkeypatch.setenv("FORMA_PROGRESS_FILE", str(path))
    monkeypatch.setenv("FORMA_PROGRESS_INDEX", "0")
    execution.report(0, "Читаем исходный файл", code="input_reading")
    assert json.loads(path.read_text(encoding="utf-8"))["message_info"]["code"] == "input_reading"
    execution.report(0.5, "legacy custom detail")
    assert json.loads(path.read_text(encoding="utf-8"))["message_info"] is None


def test_real_fast_batch_preserves_every_state_size_and_timestamp(client, png):
    job = submit(client, [("same.png", png), ("same.png", b"broken"), ("third.png", png)], "jpg")
    assert job["status"] == "partial"
    records = job["input_progress"]
    assert [item["index"] for item in records] == [0, 1, 2]
    assert [item["status"] for item in records] == ["done", "failed", "done"]
    assert all(item["started_at"] <= item["finished_at"] for item in records)
    assert records[0]["input_size"] == len(png)
    assert records[0]["output_size"] == job["outputs"][0]["size"]
    assert records[1]["output_size"] is None
    assert job["message_info"]["code"] == "job_partial"
    assert job["message_info"]["parameters"] == {"completed": 2, "total": 3, "failed": 1}
    assert job["failures"][0]["message_info"]["code"] == "failure_invalid_file"
    assert records[1]["message_info"] == job["failures"][0]["message_info"]
    assert records[0]["message_info"]["code"] == "input_done"
    recovered = JobStore(client.app.state.store.root)
    try:
        assert [item.status for item in recovered.get(job["id"]).input_progress] == ["done", "failed", "done"]
        assert recovered.get(job["id"]).message_info == job["message_info"]
        assert recovered.get(job["id"]).failures[0].action_info["code"] == "advice_invalid_file"
    finally:
        recovered.close()
    client.app.state.store.history.update(job["id"], message="legacy custom status")
    assert client.app.state.store.get(job["id"]).message_info is None


def test_live_progress_identifies_running_and_waiting_and_cancel_rolls_back(client, png, monkeypatch):
    gate = threading.Event()

    def blocked(items, target, options, progress):
        progress(
            {
                "index": 0,
                "fraction": 0.25,
                "detail": "Media",
                "state": "running",
                "media_elapsed": 15.0,
                "media_duration": 60.0,
                "eta_seconds": 90.0,
            }
        )
        while not gate.wait(0.02):
            check_cancelled()

    monkeypatch.setattr(worker, "convert_many", blocked)
    response = client.post(
        "/api/jobs", files=[("files", ("a.png", png)), ("files", ("b.png", png))], data={"target": "jpg"}
    )
    identifier = response.json()["id"]
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["input_progress"][0]["status"] == "running":
                break
            time.sleep(0.02)
        assert [item["status"] for item in job["input_progress"]] == ["running", "queued"]
        assert job["input_progress"][0]["eta_seconds"] == 90
        assert client.post(f"/api/jobs/{identifier}/cancel").status_code == 200
        cancelled = wait_job(client, identifier)
        assert all(
            item["status"] == "cancelled" and item["eta_seconds"] is None
            for item in cancelled["input_progress"]
        )
    finally:
        gate.set()


def test_real_parallel_callbacks_include_every_input_terminal_state(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    items = []
    for index in range(8):
        path = tmp_path / f"{index}.png"
        Image.new("RGB", (20, 20)).save(path)
        folder = tmp_path / str(index)
        folder.mkdir()
        items.append((path, folder / "out.jpg"))
    events = []
    result = worker.convert_many(items, "jpg", Options(), events.append)
    assert len(result) == 8
    assert {event["index"] for event in events if event.get("state") == "converted"} == set(range(8))


def test_final_snapshot_recovers_states_when_progress_file_is_unavailable(tmp_path, monkeypatch):
    source = tmp_path / "a.png"
    Image.new("RGB", (20, 20)).save(source)
    folder = tmp_path / "output"
    folder.mkdir()
    original = worker.run

    def without_progress(command, **kwargs):
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        kwargs["on_poll"] = lambda: None
        result = original(command, **kwargs)
        Path(request["progress"]).unlink(missing_ok=True)
        return result

    monkeypatch.setattr(worker, "run", without_progress)
    events = []
    assert worker.convert_many([(source, folder / "a.jpg")], "jpg", Options(), events.append)
    assert any(item.get("state") == "converted" and item.get("finished_at") for item in events)


def test_failed_publication_does_not_leave_ready_input(client, png, monkeypatch):
    repository = client.app.state.store.history
    original = repository.file_path

    def denied(identifier, output):
        raise PermissionError("write denied")

    monkeypatch.setattr(repository, "file_path", denied)
    job = submit(client, [("a.png", png)], "jpg")
    assert job["status"] == "failed" and job["input_progress"][0]["status"] == "failed"
    assert job["input_progress"][0]["output_size"] is None
    monkeypatch.setattr(repository, "file_path", original)
