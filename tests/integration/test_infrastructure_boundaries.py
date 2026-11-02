"""Infrastructure boundaries, shared legacy state, ports and real process cancellation."""

import ast
import importlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest
from domain.errors import Cancelled
from domain.models import Job
from infrastructure.processes import execution, runner
from infrastructure.processes.job_scheduler import JobScheduler
from infrastructure.storage.job_history import JobHistory
from services.ports import CancellationToken, JobRepository

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "src/backend"
ALIASES = json.loads((ROOT / "config/backend-module-aliases.json").read_text("utf-8"))


def test_infrastructure_never_imports_legacy_transport_or_service_implementations():
    blocked = {"app", "api", "desktop", "forma_desktop", "bootstrap", "fastapi", "webview"}
    for source in (BACKEND / "infrastructure").rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text("utf-8"))):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module] if isinstance(node, ast.ImportFrom) else []
            )
            for module in modules:
                assert module and module.split(".")[0] not in blocked, (source, node.lineno, module)
                assert not module.startswith("services") or module == "services.ports", (source, module)
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert not node.value.startswith(("app.", "forma_desktop.")), (source, node.lineno)
    for source in (BACKEND / "services").glob("*.py"):
        assert "infrastructure" not in {
            n.module.split(".")[0] for n in ast.walk(ast.parse(source.read_text("utf-8")))
            if isinstance(n, ast.ImportFrom) and n.module
        }


def test_every_infrastructure_module_imports_without_legacy_or_http():
    script = """
import importlib,importlib.abc,pkgutil,sys
sys.path.insert(0,sys.argv[1])
class BlockAdapters(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'app','forma_desktop','api','desktop','fastapi','webview'}:
            raise AssertionError('Infrastructure loaded adapter '+fullname)
        if fullname.startswith('services.') and fullname!='services.ports':
            raise AssertionError('Infrastructure loaded scenario '+fullname)
sys.meta_path.insert(0,BlockAdapters())
import infrastructure
for item in pkgutil.walk_packages(infrastructure.__path__,'infrastructure.'):
    importlib.import_module(item.name)
assert 'app' not in sys.modules
"""
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", script, str(BACKEND)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("legacy,canonical", ALIASES.items())
def test_legacy_module_is_the_canonical_instance(legacy, canonical, monkeypatch):
    old = importlib.import_module(legacy)
    new = importlib.import_module(canonical)
    assert old is new
    probe = object()
    monkeypatch.setattr(old, "_stage3_probe", probe, raising=False)
    assert new._stage3_probe is probe


@pytest.mark.parametrize("can_cancel", [True, False])
def test_scheduler_accepts_executor_port_and_preserves_cancel_state(tmp_path, can_cancel):
    class Future:
        def cancel(self):
            return can_cancel

    class Executor:
        calls = []

        def submit(self, function, *args):
            self.calls.append((function, args))
            return Future()

        def shutdown(self, *, wait):
            self.closed = wait

    repo = JobHistory(tmp_path)
    assert isinstance(repo, JobRepository)
    executor = Executor()
    completed = []

    def finish(identifier):
        completed.append(identifier)
        repo.update(identifier, status="cancelled")

    scheduler = JobScheduler(repo, lambda *args: None, finish, executor=executor)
    identifier = scheduler.reserve()
    job = Job(id=identifier, target="png", names=["a.jpg"], created_at=1)
    scheduler.enqueue(job, [], job.names, job.target, job.options)
    assert len(executor.calls) == 1
    assert scheduler.cancel(identifier).status == ("cancelled" if can_cancel else "cancelling")
    assert scheduler.events[identifier].is_set()
    assert completed == ([identifier] if can_cancel else [])
    scheduler.close()
    assert executor.closed is True


def test_real_owned_child_is_stopped_on_cancellation(tmp_path):
    marker = tmp_path / "owned-child.pid"
    cancel = threading.Event()
    assert isinstance(cancel, CancellationToken)
    errors = []

    def execute():
        try:
            with execution.task_context(cancel):
                runner.run([
                    sys.executable, "-c",
                    "import os,sys,time;from pathlib import Path;"
                    "Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(60)", str(marker),
                ], timeout=20, isolated=True)
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=execute)
    thread.start()
    pid = None
    created = None

    def owned_child_alive():
        if pid is None or created is None:
            return False
        try:
            return psutil.Process(pid).create_time() == created
        except psutil.NoSuchProcess:
            return False

    try:
        deadline = time.monotonic() + 10
        while pid is None and time.monotonic() < deadline:
            try:
                pid = int(marker.read_text())
            except (FileNotFoundError, ValueError):
                time.sleep(0.02)
        assert pid is not None, errors
        created = psutil.Process(pid).create_time()
        cancel.set()
        thread.join(10)
        assert not thread.is_alive()
        assert len(errors) == 1 and isinstance(errors[0], Cancelled), errors
        assert not owned_child_alive()
    finally:
        cancel.set()
        if owned_child_alive():
            psutil.Process(pid).kill()
        thread.join(10)


@pytest.mark.parametrize("frozen", [False, True])
def test_ocr_models_resolve_after_the_extra_package_level(tmp_path, monkeypatch, frozen):
    from infrastructure.engines import ocr_resources

    backend = tmp_path / "src/backend"
    bundle = tmp_path / "bundle"
    models = (bundle if frozen else backend) / "resources/tessdata"
    models.mkdir(parents=True)
    for language in ("eng", "rus", "osd"):
        (models / f"{language}.traineddata").touch()
    monkeypatch.delenv("FORMA_TESSDATA_DIR", raising=False)
    monkeypatch.setattr(ocr_resources, "__file__", str(backend / "infrastructure/engines/ocr_resources.py"))
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert ocr_resources.tessdata_dir() == models


def test_version_and_source_paths_have_one_canonical_location():
    from infrastructure import config, version

    from tools.build.project_metadata import application_version

    assert config.BACKEND_DIR == BACKEND
    assert config.FRONTEND_DIR == ROOT / "src/frontend"
    assert version.__version__ == application_version()
    assert (BACKEND / "infrastructure/VERSION").read_text("utf-8").strip() == version.__version__
    assert not (BACKEND / "app/VERSION").exists()


@pytest.mark.parametrize("module", ["app.conversion_worker", "infrastructure.workers.conversion"])
def test_old_and_new_worker_entrypoints_convert_in_an_owned_workspace(tmp_path, module):
    source = tmp_path / "source.csv"
    output = tmp_path / "output.json"
    result = tmp_path / "result.json"
    request = tmp_path / "request.json"
    source.write_text("name,value\nexample,42\n", encoding="utf-8")
    request.write_text(json.dumps({"source": str(source), "output": str(output), "target": "json",
                                  "options": {}, "result": str(result),
                                  "progress": str(tmp_path / "progress.json")}), encoding="utf-8")
    completed = subprocess.run([sys.executable, "-m", module, str(request)],
                               env={**os.environ, "PYTHONPATH": str(BACKEND), "PYTHONUTF8": "1"},
                               capture_output=True, text=True, timeout=30)
    assert completed.returncode == 0, completed.stderr
    assert "error" not in json.loads(result.read_text("utf-8"))
    assert json.loads(output.read_text("utf-8")) == [["name", "value"], ["example", "42"]]
    assert not list(tmp_path.glob(".forma-owner-*.json"))
