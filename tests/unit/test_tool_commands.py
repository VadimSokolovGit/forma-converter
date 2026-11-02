"""Tool relocation preserves imports and direct CLI use from another directory."""

import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_legacy_tool_helpers_share_canonical_modules_and_project_root():
    for old, new in [
        ("tools.project_metadata", "tools.build.project_metadata"),
        ("tools.sync_dependencies", "tools.build.sync_dependencies"),
        ("tools.prepare_calibre", "tools.build.prepare_calibre"),
        ("tools.installer_layout", "tools.packaging.installer_layout"),
        ("tools.shell_integrations", "tools.packaging.shell_integrations"),
        ("tools.msi_layout", "tools.packaging.msi_layout"),
    ]:
        legacy, canonical = importlib.import_module(old), importlib.import_module(new)
        assert legacy is canonical
        if hasattr(canonical, "ROOT"):
            assert canonical.ROOT == ROOT
    metadata = importlib.import_module("tools.build.project_metadata")
    assert metadata.application_version() == (ROOT / "src/backend/infrastructure/VERSION").read_text().strip()


def test_old_and_canonical_metadata_and_packaging_help_work_outside_project(tmp_path):
    version = (ROOT / "src/backend/infrastructure/VERSION").read_text().strip()
    for file, arguments, expected in [
        ("tools/project_metadata.py", [], version),
        ("tools/build/project_metadata.py", [], version),
        ("tools/msi_layout.py", ["--help"], "--version"),
        ("tools/packaging/msi_layout.py", ["--help"], "--version"),
        ("tools/package_macos.py", ["--help"], "--output"),
        ("tools/packaging/package_macos.py", ["--help"], "--output"),
    ]:
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(ROOT / file), *arguments],
            cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        assert result.returncode == 0, (file, result.stdout, result.stderr)
        assert expected in result.stdout
