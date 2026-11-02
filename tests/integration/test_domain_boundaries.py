"""Architectural boundaries and compatibility of the extracted domain."""

import ast
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from domain.errors import Cancelled, RuleError
from domain.input_progress import finish_inputs
from domain.models import InputProgress, Job
from domain.settings import Options

ROOT = Path(__file__).resolve().parents[2]
DOMAIN = ROOT / "src/backend/domain"


def test_domain_imports_only_pure_dependencies_and_has_no_io_calls():
    allowed = {
        "domain", "pydantic", "typing", "dataclasses", "pathlib", "uuid", "enum", "re", "base64", "binascii"
    }
    io_calls = {
        "open", "read_text", "read_bytes", "write_text", "write_bytes", "mkdir", "exists",
        "stat", "resolve", "unlink", "rename", "replace", "glob", "rglob", "iterdir",
        "getenv", "time", "monotonic", "uuid4", "__import__",
    }
    for source in DOMAIN.rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in allowed for alias in node.names), source
            if isinstance(node, ast.ImportFrom):
                assert node.level == 0 and node.module.split(".")[0] in allowed, source
            if isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else (
                    node.func.attr if isinstance(node.func, ast.Attribute) else None
                )
                assert name not in io_calls, (source, node.lineno, name)


def test_domain_can_import_without_app_engines_http_or_desktop():
    script = """
import importlib, importlib.abc, pkgutil, sys
sys.path.insert(0, sys.argv[1])
class BlockAdapters(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'app', 'forma_desktop', 'api', 'desktop', 'services', 'infrastructure',
            'fastapi', 'PIL', 'cv2', 'numpy', 'psutil', 'webview'
        }:
            raise AssertionError('Domain tried to load ' + fullname)
sys.meta_path.insert(0, BlockAdapters())
import domain
for module in pkgutil.walk_packages(domain.__path__, 'domain.'):
    importlib.import_module(module.name)
assert 'app' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(ROOT / "src/backend")],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("module", [
    "models", "settings", "input_files", "job_status", "execution_plan", "compression_budget",
    "failure_categories", "notices", "option_selection",
])
def test_legacy_exports_share_the_same_domain_objects(module):
    canonical = importlib.import_module("domain." + module)
    legacy = importlib.import_module("app." + module)
    for name, value in vars(legacy).items():
        if not name.startswith("_"):
            assert getattr(canonical, name) is value


def test_cancellation_is_one_exception_across_state_rules_and_worker():
    from domain.job_status import validate_transition

    from app.execution import Cancelled as WorkerCancelled

    assert WorkerCancelled is Cancelled
    with pytest.raises(WorkerCancelled):
        validate_transition("cancelling", "done")


@pytest.mark.parametrize("settings,target,count,code,status", [
    ({"merge": True}, "jpg", 1, "merge_pdf_only", 400),
    ({"operation": "compress", "compression_total_bytes": 1024}, "zip", 2,
     "compression_total_minimum", 429),
])
def test_domain_rule_errors_are_transport_free_and_legacy_request_status_survives(
    settings, target, count, code, status,
):
    from app.errors import PreparationError
    from app.job_preparation import prepare_job

    with pytest.raises(RuleError) as error:
        Options(**settings).grouped().validate_operation(target, count)
    assert error.value.code == code
    assert not hasattr(error.value, "status_code")
    with pytest.raises(PreparationError) as request:
        prepare_job(["one.png"] * count, target, settings)
    assert request.value.status_code == status
    assert request.value.error_info == error.value.error_info


def test_final_input_projection_uses_the_supplied_clock_and_does_not_mutate_history():
    job = Job(id="clock", target="jpg", names=["a.png"], created_at=1, status="cancelled",
              input_progress=[InputProgress(index=0, status="running", started_at=2)])
    before = job.model_dump()
    first = finish_inputs(job, now=42)
    second = finish_inputs(job, now=42)
    assert first == second
    assert first[0].finished_at == 42
    assert first[0].status == "cancelled"
    assert job.model_dump() == before


def test_old_history_and_preset_roundtrip_keep_ids_settings_and_status(tmp_path):
    from domain.presets import Preset
    from domain.scan_settings import ScanSettings

    from app.models import Job as LegacyJob
    from app.presets import Preset as LegacyPreset
    from app.presets import PresetStore
    from app.scan_editor import ScanSettings as LegacyScanSettings

    assert LegacyPreset is Preset
    assert LegacyScanSettings is ScanSettings
    old = {"id": "old", "target": "png", "names": ["a.jpg", "b.jpg"], "created_at": 1,
           "status": "partial", "options": {"input_rotations": [90, 270],
           "archive_selections": [["a.txt"], ["b.txt"]], "compression_total_bytes": 4096}}
    restored = LegacyJob.model_validate_json(json.dumps(old))
    stable = Job.model_validate_json(restored.model_dump_json())
    assert stable.model_dump() == restored.model_dump()
    assert [item.rotation for item in stable.inputs] == [90, 270]
    assert [item.archive_members for item in stable.inputs] == [["a.txt"], ["b.txt"]]
    preset = Preset(id="old", name="Keep name", target="png", options=stable.options)
    (tmp_path / "presets.json").write_text(json.dumps([preset.model_dump()]), encoding="utf-8")
    assert PresetStore(tmp_path).list()[0].model_dump() == preset.model_dump()


def test_packaging_discovers_the_domain_package():
    import tomllib

    from setuptools import find_packages

    metadata = tomllib.loads((ROOT / "src/backend/pyproject.toml").read_text("utf-8"))
    patterns = metadata["tool"]["setuptools"]["packages"]["find"]["include"]
    assert "domain" in find_packages(str(ROOT / "src/backend"), include=patterns)
