"""Application scenarios must work with ports only, without disk, engines or transports."""

import ast
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from domain.conversion_results import BatchResult
from domain.errors import Cancelled, ConversionError
from domain.job_status import JobStatus, validate_transition
from domain.models import InputFailure, Job
from domain.presets import PresetInput
from domain.settings import Options
from services.editors import EditorService
from services.errors import PreparationError, RejectionReason
from services.job_execution import JobExecution
from services.job_preparation import PreparationService
from services.jobs import JobStore
from services.presets import PresetService

ROOT = Path(__file__).resolve().parents[2]


def test_services_import_only_domain_ports_and_pure_libraries():
    allowed = {
        "__future__", "services", "domain", "pathlib", "collections", "contextlib", "typing",
        "dataclasses", "logging", "math", "re", "enum", "pydantic",
    }
    forbidden_io = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "stat", "resolve"}
    for source in (ROOT / "src/backend/services").rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in allowed for alias in node.names), source
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0 and node.module.split(".")[0] in allowed, source
            elif isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else (
                    node.func.attr if isinstance(node.func, ast.Attribute) else None
                )
                assert name not in forbidden_io, (source, node.lineno, name)


def test_services_import_in_isolation_without_bootstrap_or_infrastructure():
    script = """
import importlib,importlib.abc,pkgutil,sys
sys.path.insert(0,sys.argv[1])
class BlockConcrete(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {
            'app','bootstrap','infrastructure','api','desktop','forma_desktop',
            'fastapi','webview','PIL','cv2','numpy','psutil'
        }:
            raise AssertionError('Services loaded '+fullname)
sys.meta_path.insert(0,BlockConcrete())
import services
for item in pkgutil.walk_packages(services.__path__,'services.'):
    importlib.import_module(item.name)
assert 'infrastructure' not in sys.modules
assert 'bootstrap' not in sys.modules
"""
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", script, str(ROOT / "src/backend")],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("names,target,settings,reason,code", [
    ([], "jpg", {}, RejectionReason.INVALID, "file_count"),
    (["a.png"], "../jpg", {}, RejectionReason.INVALID, "unknown_target"),
    (["a.png", "b.png"], "zip", {"operation": "compress", "compression_total_bytes": 1024},
     RejectionReason.RESOURCE_LIMIT, "compression_total_minimum"),
    (["a.png"], "jpg", {}, RejectionReason.ENGINE_MISSING, "preparation_engine_missing"),
])
def test_preparation_rejects_by_application_reason_without_http(names, target, settings, reason, code):
    service = PreparationService(lambda: {"images": {"available": False, "name": "Fake", "hint": "Install"}},
                                 max_files=20)
    with pytest.raises(PreparationError) as caught:
        service.prepare_job(names, target, settings)
    assert caught.value.reason == reason
    assert caught.value.code == code
    assert not hasattr(caught.value, "status_code")


class Clock:
    def time(self):
        return 42.0

    def monotonic(self):
        return 100.0


class Files:
    def __init__(self, sizes):
        self.sizes = dict(sizes)
        self.copies, self.removed = [], []
        self.fail_copy = False

    def size(self, path):
        return self.sizes[path]

    def is_file(self, path):
        return path in self.sizes

    def mkdir(self, path):
        pass

    def move(self, source, destination):
        self.sizes[destination] = self.sizes.pop(source)

    def copy(self, source, destination):
        if self.fail_copy:
            raise OSError("copy failed")
        self.copies.append((source, destination))
        self.sizes[destination] = self.sizes[source]

    def remove_tree(self, root, *, ignore_errors=False):
        self.removed.append(root)
        for path in list(self.sizes):
            if path.is_relative_to(root):
                del self.sizes[path]

    def unlink(self, path, *, missing_ok=False):
        self.sizes.pop(path, None)


class Repository:
    def __init__(self, job, sources):
        self.root = Path("nonexistent-stage4-memory-root")
        self.lock = threading.RLock()
        self.jobs = {job.id: job}
        self.sources = sources
        self.updates = []

    def get(self, identifier):
        return self.jobs[identifier].model_copy(deep=True)

    def update(self, identifier, **changes):
        job = self.jobs[identifier]
        if "status" in changes:
            changes["status"] = validate_transition(job.status, changes["status"])
        for key, value in changes.items():
            setattr(job, key, value)
        self.updates.append(changes)

    def _sources(self, job):
        return list(self.sources)

    def _retain_retry(self, identifier):
        return True

    def file_path(self, identifier, item):
        return self.root / identifier / "output" / (item.id + Path(item.name).suffix)


def memory_job():
    sources = [Path("nonexistent-inputs/a.png"), Path("nonexistent-inputs/b.png")]
    options = Options(input_rotations=[90, 270], archive_selections=[["a.txt"], ["b.txt"]])
    job = Job(id="old", names=["первый.png", "второй.png"], target="jpg", created_at=1, options=options)
    return job, sources, Repository(job, sources), Files(dict.fromkeys(sources, 10))


def memory_store(repo, files):
    class Scheduler:
        def reserve(self):
            return "fresh"

        def enqueue(self, job, *args):
            repo.jobs[job.id] = job
            return job.model_copy(deep=True)

    return JobStore(history=repo, files=files, clock=Clock(), scheduler=Scheduler(),
                    downloads=SimpleNamespace(pins={}), execution=object(), temporary=object(),
                    local_inputs=object(), cleanup_workspaces=lambda _: None,
                    temporary_root=Path("not-real"), features=object())


def test_job_creation_uses_size_and_clock_ports_without_real_files():
    job, sources, repo, files = memory_job()
    store = memory_store(repo, files)
    created = store.submit("fresh", sources, job.names, job.target, job.options)
    assert created.created_at == 42
    assert created.input_size == 20
    assert [item.input_size for item in created.input_progress] == [10, 10]
    assert [item.rotation for item in created.inputs] == [90, 270]


def test_partial_retry_selects_matching_ids_and_options_without_mutating_history():
    job, sources, repo, files = memory_job()
    job.status = JobStatus.PARTIAL
    job.failures = [InputFailure(index=1, message="bad", action="retry", code="invalid_file")]
    before = job.model_dump()
    retried = memory_store(repo, files).retry("old")
    assert retried.names == ["второй.png"]
    assert retried.inputs[0].id == job.inputs[1].id
    assert retried.options.input_rotations == [270]
    assert retried.options.archive_selections == [["b.txt"]]
    assert retried.retry_of == "old"
    assert [pair[0] for pair in files.copies] == [sources[1]]
    assert job.model_dump() == before


def test_retry_copy_failure_removes_only_the_new_workspace():
    job, sources, repo, files = memory_job()
    job.status = JobStatus.FAILED
    files.fail_copy = True
    with pytest.raises(OSError, match="copy failed"):
        memory_store(repo, files).retry("old")
    assert files.removed == [repo.root / "fresh"]
    assert all(files.is_file(source) for source in sources)
    assert set(repo.jobs) == {"old"}


class Cancellation:
    cancelled = False

    @contextmanager
    def task_context(self, event):
        yield

    def check_cancelled(self):
        if self.cancelled:
            raise Cancelled("cancelled", code="task_cancelled")


def pipeline(repo, files, engine, cancellation, completion=None):
    return JobExecution(repo, lambda _: cancellation, lambda: completion, files=files, clock=Clock(),
                        engine=engine, cancellation=cancellation, merger=object(), local_inputs=object())


def test_pipeline_partial_success_keeps_source_identity_and_final_progress():
    job, sources, repo, files = memory_job()

    class Engine:
        def convert_many(self, items, target, options, progress):
            progress({"index": 0, "fraction": 1, "detail": "ok", "state": "converted"})
            files.sizes[items[0].output] = 8
            return BatchResult([items[0].output], [
                {"index": 1, "message": "bad", "action": "retry", "code": "invalid_file"},
            ])

    pipeline(repo, files, Engine(), Cancellation())._process(
        job.id, sources, job.names, job.target, job.options
    )
    result = repo.get(job.id)
    assert result.status == "partial"
    assert result.outputs[0].source_id == job.inputs[0].id
    assert result.output_size == 8 and result.finished_at == 42
    assert result.retry_available
    assert [item.status for item in result.input_progress] == ["done", "failed"]
    assert repo.root / job.id / "work" in files.removed


@pytest.mark.parametrize("cancel_during_completion", [False, True])
def test_cancellation_never_publishes_ready_outputs(cancel_during_completion):
    job, sources, repo, files = memory_job()
    cancellation = Cancellation()

    class Engine:
        def convert_many(self, items, *args):
            files.sizes[items[0].output] = 8
            if not cancel_during_completion:
                cancellation.cancelled = True
            return BatchResult([items[0].output])

    observed = []

    def completed(snapshot):
        observed.append(repo.get(job.id).status)
        cancellation.cancelled = True

    pipeline(repo, files, Engine(), cancellation, completed)._process(
        job.id, sources, job.names, job.target, job.options,
    )
    result = repo.get(job.id)
    assert result.status == "cancelled" and not result.outputs
    assert observed == (["running"] if cancel_during_completion else [])
    assert repo.root / job.id / "output" in files.removed
    assert all(files.is_file(source) for source in sources)


def test_profile_validation_and_write_are_one_repository_transaction():
    class Lock:
        owned = False

        def __enter__(self):
            self.owned = True

        def __exit__(self, *args):
            self.owned = False

    class Repository:
        lock = Lock()
        values = []
        writes = 0

        def list(self):
            return list(self.values)

        def write(self, values):
            assert self.lock.owned
            self.values = list(values)
            self.writes += 1

    repo, identifiers = Repository(), []
    service = PresetService(repo, lambda: identifiers.append("new") or "new")
    preset = service.save(PresetInput(name="Фото", target="jpg"))
    with pytest.raises(ConversionError) as duplicate:
        service.save(PresetInput(name="фото", target="jpg"))
    assert duplicate.value.code == "preset_name_exists"
    assert identifiers == ["new"] and repo.writes == 1
    assert not service.delete("unknown")
    assert service.delete(preset.id) and repo.values == []


def test_scan_service_decodes_validates_and_calls_only_the_injected_processor():
    calls = []

    class Scan:
        def process(self, content, settings):
            calls.append((content, settings.mode))
            return {"processed": True}

    editor = EditorService(object(), Scan(), max_file_bytes=1024)
    assert editor.scan_from_data_url("data:image/png;base64,YWJj", {"mode": "gray"}) == {"processed": True}
    assert calls == [(b"abc", "gray")]
    with pytest.raises(ConversionError) as error:
        editor.scan_from_data_url("bad", {})
    assert error.value.code == "scan_invalid" and len(calls) == 1
    with pytest.raises(ConversionError) as error:
        editor.process_scan(b"", SimpleNamespace())
    assert error.value.code == "scan_bytes" and len(calls) == 1


@pytest.mark.parametrize("with_inputs", [False, True])
def test_native_scan_adapter_remains_usable_without_file_grants(with_inputs):
    from forma_desktop.bridge import DesktopApi

    editor = EditorService(object(), object(), max_file_bytes=1024)
    inputs = SimpleNamespace(features=SimpleNamespace(editors=editor)) if with_inputs else None
    result = DesktopApi(None, inputs=inputs).process_scan("invalid", {})
    assert result["ok"] is False
    assert result["error_info"]["code"] == "scan_invalid"
