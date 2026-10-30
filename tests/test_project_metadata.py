"""Release metadata and platform dependency contracts."""

import re
import tomllib
from pathlib import Path

import pytest
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from app.main import create_app
from app.version import __version__
from tools.project_metadata import application_version
from tools.sync_dependencies import MANIFEST, TARGETS, generated_inputs, manifest_digest

ROOT = Path(__file__).resolve().parents[1]


def test_release_version_is_shared_by_api_and_distribution():
    assert create_app().version == application_version() == __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    metadata = tomllib.loads(MANIFEST.read_text("utf-8"))
    assert "version" not in metadata["project"]
    assert metadata["tool"]["setuptools"]["dynamic"]["version"] == {"file": "app/VERSION"}
    assert "VERSION" in metadata["tool"]["setuptools"]["package-data"]["app"]


@pytest.mark.parametrize("filename,expected", generated_inputs().items())
def test_dependency_inputs_are_generated(filename, expected):
    assert (ROOT / "requirements" / filename).read_text("utf-8") == expected


@pytest.mark.parametrize("target", TARGETS)
def test_platform_locks_include_matching_direct_pins_and_hashes(target):
    _, filename = TARGETS[target]
    content = (ROOT / "requirements" / filename).read_text("utf-8")
    assert f"# pyproject-sha256: {manifest_digest()}" in content.splitlines()[:3]
    packages = {}
    for block in re.split(r"\n(?=[a-zA-Z0-9])", content):
        line = block.splitlines()[0]
        if line.startswith("#"):
            continue
        match = re.match(r"([a-zA-Z0-9_.-]+)==([^ ;\\]+)", line)
        assert match, line
        assert "--hash=sha256:" in block
        packages[canonicalize_name(match[1])] = match[2]
    environment = default_environment()
    macos = target.startswith("macos")
    environment.update(
        sys_platform="darwin" if macos else "win32",
        platform_system="Darwin" if macos else "Windows",
        platform_machine="arm64" if target == "macos-arm64" else "x86_64" if macos else "AMD64",
        os_name="posix" if macos else "nt",
        python_version="3.12", python_full_version="3.12.14",
    )
    project = tomllib.loads(MANIFEST.read_text("utf-8"))["project"]
    dependencies = list(project["dependencies"])
    if target != "windows-runtime":
        dependencies += project["optional-dependencies"]["dev"]
    if target not in {"windows-runtime", "windows-dev"}:
        dependencies += project["optional-dependencies"]["desktop"]
    for text in dependencies:
        requirement = Requirement(text)
        if requirement.marker and not requirement.marker.evaluate(environment):
            continue
        assert packages[canonicalize_name(requirement.name)] in requirement.specifier
    if macos:
        assert "pywin32" not in packages
        assert "pythonnet" not in packages
        assert "pyobjc-core" in packages
    else:
        assert "pywin32" in packages
        assert "pyobjc-core" not in packages


@pytest.mark.parametrize("platform", ["desktop", "macos"])
def test_frozen_build_includes_canonical_version(platform):
    source = (ROOT / "deploy" / platform / "Forma.spec").read_text("utf-8")
    assert "(str(root / 'src/backend/app/VERSION'), 'app')" in source
