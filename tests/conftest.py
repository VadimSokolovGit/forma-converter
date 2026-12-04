"""Shared pytest configuration only; importing it never loads Forma or its engines."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# These are explicit CLI/lifecycle programs, never automatic pytest suites.
collect_ignore = ["integration/frozen", "installer/macos"]


def pytest_collection_modifyitems(items):
    for item in items:
        relative = item.path.relative_to(ROOT / "tests")
        item.add_marker(pytest.mark.unit if relative.parts[0] == "unit" else pytest.mark.integration)


def pytest_configure(config):
    results = ROOT / "storage/test-results"
    results.mkdir(parents=True, exist_ok=True)
    if not config.option.basetemp:
        config.option.basetemp = str(results / "tmp")
