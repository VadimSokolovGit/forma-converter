"""Compatibility CLI; implementation lives in the tests tree."""

import importlib
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    runpy.run_path(str(ROOT / "tests/integration/frozen/smoke_installed_components.py"), run_name="__main__")
else:
    sys.modules[__name__] = importlib.import_module("tests.integration.frozen.smoke_installed_components")
