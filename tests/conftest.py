import io
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config as app_config
from app.main import app


def pytest_collection_modifyitems(items):
    root = Path(__file__).resolve().parents[1]
    unit = set(json.loads((root / "config/test-suites.json").read_text("utf-8"))["unit"])
    for item in items:
        item.add_marker(pytest.mark.unit if item.path.name in unit else pytest.mark.integration)


def pytest_configure(config):
    results = app_config.STORAGE_DIR / "test-results"
    results.mkdir(parents=True, exist_ok=True)
    if not config.option.basetemp:
        config.option.basetemp = str(results / "tmp")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app_config, "DATA_DIR", tmp_path / "jobs")
    with TestClient(app) as session:
        yield session


@pytest.fixture
def png():
    buffer = io.BytesIO()
    Image.new("RGBA", (96, 64), (210, 100, 50, 120)).save(buffer, "PNG")
    return buffer.getvalue()


def wait_job(client, identifier, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{identifier}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in ("done", "partial", "failed", "cancelled"):
            return job
        time.sleep(0.025)
    pytest.fail("Задание не завершилось вовремя")


def submit(client, files, target, options="{}"):
    response = client.post(
        "/api/jobs", files=[("files", item) for item in files], data={"target": target, "options": options}
    )
    assert response.status_code == 202, response.text
    return wait_job(client, response.json()["id"])


def result_bytes(client, job, index=0):
    item = job["outputs"][index]
    response = client.get(f"/api/jobs/{job['id']}/files/{item['id']}")
    assert response.status_code == 200
    return response.content
