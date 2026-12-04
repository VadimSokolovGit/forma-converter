"""The normal test runner must never import UI for units or collect lifecycle CLIs."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_unit_collection_does_not_import_api_native_or_engines():
    script = """
import importlib.abc,sys
sys.path.insert(0,sys.argv[1])
class UnitBoundary(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'app','api','desktop','forma_desktop','bootstrap',
                                     'fastapi','webview','PIL','cv2','numpy'}:
            raise AssertionError('Unit collection loaded '+fullname)
        if fullname.startswith(('infrastructure.engines','infrastructure.workers')):
            raise AssertionError('Unit collection loaded '+fullname)
sys.meta_path.insert(0,UnitBoundary())
import pytest
raise SystemExit(pytest.main(['-c','src/backend/pyproject.toml','tests/unit','--collect-only','-q']))
"""
    result = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", "-c", script, str(ROOT / "src/backend")],
        cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "tests collected" in result.stdout


def test_automatic_discovery_excludes_frozen_and_installer_programs():
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", "-c", "src/backend/pyproject.toml",
         "tests", "--collect-only", "-q"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    identifiers = [line for line in result.stdout.splitlines() if "::test_" in line]
    assert identifiers
    assert len(identifiers) == len(set(identifiers))
    assert any(line.startswith("unit/") for line in identifiers)
    assert any(line.startswith("integration/") for line in identifiers)
    assert any(line.startswith("installer/") for line in identifiers)
    assert not any(line.startswith(("integration/frozen/", "installer/macos/", "browser/", "tools/"))
                   for line in identifiers)
