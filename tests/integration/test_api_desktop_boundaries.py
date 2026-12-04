"""Canonical transport packages, launchers and startup keep existing contracts."""

import ast
import importlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from services.inspection import InspectionService

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "src/backend"


def test_routes_do_not_import_native_or_engine_implementations():
    # Thin legacy request translators preserve exception types and patch points.
    compatibility = {"app.errors", "app.filenames", "app.job_preparation", "app.formats"}
    for folder in ("api", "desktop"):
        for source in (BACKEND / folder).glob("*.py"):
            for node in ast.walk(ast.parse(source.read_text("utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) else []
                )
                for name in names:
                    assert name is not None
                    if folder == "api":
                        assert not name.startswith(("desktop", "forma_desktop")), (source, name)
                        assert not name.startswith(("infrastructure.engines", "infrastructure.files",
                                                    "infrastructure.storage")), (source, name)
                        if name.startswith("app."):
                            assert name in compatibility, (source, name)
                    else:
                        assert not name.startswith("api.") or (
                            source.name == "launcher.py" and name == "api.main"
                        ), (source, name)
                        assert not name.startswith("infrastructure.engines"), (source, name)


def test_factory_accepts_assembled_queue_and_closes_it(tmp_path, monkeypatch):
    from api.main import create_app
    from infrastructure import config

    events = []
    features = SimpleNamespace(presets=object())

    class Queue:
        def __init__(self, root):
            events.append(("create", root))
            self.features = features

        def cleanup(self):
            events.append("cleanup")

        def close(self):
            events.append("close")

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")
    application = create_app(store_factory=Queue)
    assert events == []
    with TestClient(application) as client:
        assert client.get("/").status_code == 200
        assert application.state.features is features
        assert application.state.presets is features.presets
    assert events == [("create", tmp_path / "jobs"), "close"]
    assert not (tmp_path / "jobs").exists()


def test_inspection_service_uses_only_the_injected_port():
    calls = []

    class Inspector:
        supported_inputs = {"png", "xlsx"}

        def detect_extension(self, source):
            calls.append(("detect", source))
            return "png", "image/png"

        def source_extension(self, path):
            calls.append(("source", path))
            return "xlsx"

        def sheet_names(self, source):
            calls.append(("sheets", source))
            return ["Sheet 1"]

    service = InspectionService(Inspector())
    sentinel = object()
    assert service.supported_inputs == {"png", "xlsx"}
    assert service.detect_extension(sentinel) == ("png", "image/png")
    assert service.source_extension(sentinel) == "xlsx"
    assert service.sheet_names(sentinel) == ["Sheet 1"]
    assert calls == [("detect", sentinel), ("source", sentinel), ("sheets", sentinel)]


@pytest.mark.parametrize("entry,arguments", [
    ("script-desktop", ["--version"]),
    ("module-desktop", ["--version"]),
    ("script-web", ["--help"]),
    ("module-web", ["--help"]),
])
def test_cli_entrypoints_do_not_load_a_window_or_start_services(entry, arguments, tmp_path):
    script = """
import importlib.abc,runpy,sys
sys.path.insert(0,sys.argv[1])
class NoWindow(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'webview','clr','AppKit'}:
            raise AssertionError('CLI loaded a window: '+fullname)
sys.meta_path.insert(0,NoWindow())
kind=sys.argv[2];sys.argv=['forma',*sys.argv[3:]]
if kind.startswith('script'):
    runpy.run_path(sys.path[0]+('/desktop.py' if kind.endswith('desktop') else '/run.py'),run_name='__main__')
else:
    runpy.run_module('desktop' if kind.endswith('desktop') else 'api',run_name='__main__')
"""
    completed = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", "-c", script, str(BACKEND), entry, *arguments],
        env={**os.environ, "FORMA_STORAGE_DIR": str(tmp_path)},
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    expected = (BACKEND / "infrastructure/VERSION").read_text("utf-8").strip()
    assert (expected if entry.endswith("desktop") else "--no-browser") in completed.stdout
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("fail_window", [False, True])
def test_desktop_startup_uses_public_factory_and_cleans_loopback(tmp_path, monkeypatch, fail_window):
    from desktop import launcher, server, window
    from infrastructure import config

    created, shown, errors = [], [], []
    real_server = server.LocalServer

    def make_server(application):
        instance = real_server(application)
        created.append(instance)
        return instance

    def make_window(instance, storage, icon):
        runtime = json.loads((storage / "runtime.json").read_text("utf-8"))
        assert runtime["url"] == instance.url
        assert instance.socket.getsockname()[0] == "127.0.0.1"
        with urllib.request.urlopen(instance.url + "/api/jobs", timeout=5) as response:
            assert json.load(response) == []
        if fail_window:
            raise RuntimeError("test native startup failure")
        return object()

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(launcher, "configure_logging", lambda storage: None)
    monkeypatch.setattr(launcher.multiprocessing, "freeze_support", lambda: None)
    monkeypatch.setattr(launcher.sys, "argv", ["forma", "--data-dir", str(tmp_path)])
    monkeypatch.setattr(launcher.sys, "platform", "win32")
    monkeypatch.setenv("FORMA_STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("FORMA_DESKTOP", "1")
    monkeypatch.setattr(server, "LocalServer", make_server)
    monkeypatch.setattr(window, "create_window", make_window)
    monkeypatch.setattr(window, "run_window", lambda *args: shown.append(args))
    monkeypatch.setattr(window, "show_error", errors.append)
    assert launcher.main() == (1 if fail_window else 0)
    assert len(created) == 1
    assert created[0].application.state.store.scheduler.closed
    assert not created[0].thread.is_alive()
    assert created[0].socket.fileno() == -1
    assert not (tmp_path / "runtime.json").exists()
    assert bool(shown) is not fail_window
    assert bool(errors) is fail_window


def test_legacy_factory_and_native_modules_share_canonical_state():
    for old, new in [("app.main", "api.main"), ("app.api.jobs", "api.jobs"),
                     ("forma_desktop.bridge", "desktop.bridge"),
                     ("forma_desktop.window", "desktop.window")]:
        assert importlib.import_module(old) is importlib.import_module(new)


@pytest.mark.parametrize("flag,module", [
    ("--office-worker", "office"),
    ("--pdf-word-worker", "pdf_word"),
    ("--ocr-worker", "ocr"),
    ("--scan-worker", "scan"),
    ("--conversion-worker", "conversion"),
])
def test_native_worker_modes_dispatch_without_api_or_window(monkeypatch, tmp_path, flag, module):
    from desktop import launcher

    calls = []
    worker = importlib.import_module("infrastructure.workers." + module)
    monkeypatch.setattr(worker, "main", lambda *args: calls.append(args) or 0)
    monkeypatch.setattr(launcher, "configure_logging", lambda *args: None)
    monkeypatch.setattr(launcher.multiprocessing, "freeze_support", lambda: None)
    monkeypatch.setattr(launcher.sys, "argv", ["forma", flag, "input", "output"])
    monkeypatch.setenv("FORMA_STORAGE_DIR", str(tmp_path))
    assert launcher.main() == 0
    assert calls == [("input", "output")]
    assert not list(tmp_path.iterdir())


def test_secondary_desktop_invocation_focuses_existing_instance(tmp_path, monkeypatch):
    from desktop import instance, launcher, window

    calls = []

    class Existing:
        primary = False

        def __init__(self, storage):
            calls.append(("instance", storage))

        def focus_existing(self):
            calls.append("focus")

        def close(self):
            calls.append("close")

    monkeypatch.setattr(instance, "SingleInstance", Existing)
    monkeypatch.setattr(launcher, "configure_logging", lambda *args: None)
    monkeypatch.setattr(launcher.multiprocessing, "freeze_support", lambda: None)
    monkeypatch.setattr(launcher.sys, "argv", ["forma", "--data-dir", str(tmp_path)])
    monkeypatch.setenv("FORMA_STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("FORMA_DESKTOP", "1")
    monkeypatch.setattr(window, "create_window", lambda *args: pytest.fail("created a second window"))
    assert launcher.main() == 0
    assert calls == [("instance", tmp_path), "focus", "close"]
    assert not list(tmp_path.iterdir())
