import threading

import pytest

from app.errors import ConversionError
from app.job_history import JobHistory
from app.job_status import JobStatus, validate_transition
from app.jobs import JobStore
from app.models import Job
from tests.fixtures.jobs import wait_job


def test_repository_validates_transition_before_mutating_snapshot(tmp_path):
    repository = JobHistory(tmp_path)
    (tmp_path / "one").mkdir()
    repository.jobs["one"] = Job(id="one", target="pdf", names=[], created_at=1)
    repository.update("one", status="running")
    repository.update("one", status="done", progress=100)
    with pytest.raises(ConversionError):
        repository.update("one", status="running", progress=0)
    result = repository.get("one")
    assert result.status == JobStatus.DONE
    assert result.progress == 100
    assert '"status":"done"' in result.model_dump_json()


@pytest.mark.parametrize("status", ["done", "partial", "failed", "cancelled"])
def test_terminal_execution_cannot_be_restarted(status):
    with pytest.raises(ConversionError):
        validate_transition(status, "queued")
    assert validate_transition(status, status).value == status


def test_cancellation_wins_race_with_final_publication(client, png, monkeypatch):
    store = client.app.state.store
    reached, release = threading.Event(), threading.Event()
    update = store.history.update

    def hold_publication(identifier, **changes):
        if changes.get("status") == "done":
            reached.set()
            assert release.wait(10)
        return update(identifier, **changes)

    monkeypatch.setattr(store.history, "update", hold_publication)
    response = client.post("/api/jobs", files={"files": ("photo.png", png)}, data={"target": "jpg"})
    identifier = response.json()["id"]
    try:
        assert reached.wait(10)
        assert client.post(f"/api/jobs/{identifier}/cancel").status_code == 200
    finally:
        release.set()
    job = wait_job(client, identifier)
    assert job["status"] == "cancelled", job
    assert job["outputs"] == []
    assert not (store.root / identifier / "output").exists()
    assert job["retry_available"]


def test_closed_scheduler_rejects_reservation_without_creating_directory(tmp_path):
    store = JobStore(tmp_path)
    store.close()
    with pytest.raises(ConversionError, match="завершает работу"):
        store.reserve()
    assert not list(tmp_path.iterdir())
