import json
import socket
import sys
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI
from forma_desktop.instance import SingleInstance
from forma_desktop.server import LocalServer

from app.converters.office import worker_command
from app.paths import resolve_paths, user_data_dir


def test_source_paths_keep_web_storage_and_assets(tmp_path):
    root = tmp_path / "project"
    paths = resolve_paths(root / "src/backend/app/config.py", frozen=False, environ={})
    assert paths.root == root
    assert paths.backend == root / "src/backend"
    assert paths.frontend == root / "src/frontend"
    assert paths.jobs == root / "storage/jobs"


def test_frozen_paths_use_bundled_resources_and_user_storage(tmp_path):
    install = tmp_path / "portable"
    paths = resolve_paths(
        install / "_internal/app/config.py",
        frozen=True,
        bundle_dir=install / "_internal",
        executable=install / "Forma.exe",
        environ={"LOCALAPPDATA": str(tmp_path / "user")},
    )
    assert paths.root == install
    assert paths.frontend == install / "_internal/frontend"
    assert paths.jobs == tmp_path / "user/Forma/jobs"
    assert not paths.storage.is_relative_to(install)


def test_desktop_source_can_override_storage_for_testing(tmp_path):
    paths = resolve_paths(
        tmp_path / "src/backend/app/config.py",
        frozen=False,
        environ={
            "FORMA_DESKTOP": "1",
            "FORMA_STORAGE_DIR": str(tmp_path / "check"),
            "FORMA_DATA_DIR": str(tmp_path / "custom-jobs"),
        },
    )
    assert paths.storage == tmp_path / "check"
    assert paths.jobs == tmp_path / "custom-jobs"
    assert user_data_dir({"LOCALAPPDATA": str(tmp_path)}) == tmp_path / "Forma"


def test_frozen_office_worker_is_not_started_as_python_module(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    command = worker_command("document", Path("input.docx"), Path("output.pdf"), "pdf")
    assert command[1:3] == ["--office-worker", "document"]
    assert "-m" not in command


def test_source_office_worker_keeps_module_execution(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    command = worker_command("document", Path("input.docx"), Path("output.pdf"), "pdf")
    assert command[1:4] == ["-m", "infrastructure.workers.office", "document"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows single-instance guard")
def test_single_instance_guard_releases_handle(tmp_path):
    first = SingleInstance(tmp_path)
    second = SingleInstance(tmp_path)
    try:
        assert first.primary
        assert not second.primary
    finally:
        second.close()
        first.close()
    again = SingleInstance(tmp_path)
    try:
        assert again.primary
    finally:
        again.close()


def test_desktop_server_uses_free_port_and_stops():
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"ok": True}

    server = LocalServer(app)
    try:
        server.start()
        with urllib.request.urlopen(server.url + "/health", timeout=3) as response:
            assert json.load(response) == {"ok": True}
        assert not server.active_jobs()
    finally:
        server.close()
    assert not server.thread.is_alive()
    with socket.socket() as client:
        assert client.connect_ex(("127.0.0.1", server.port)) != 0
