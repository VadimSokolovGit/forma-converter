"""Compatibility command; canonical implementation lives in organized tools."""

import importlib
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    runpy.run_path(str(ROOT / "tools/diagnostics/benchmarks/benchmark-conversion.py"), run_name="__main__")
else:
    sys.modules[__name__] = importlib.import_module("tools.diagnostics.benchmarks.benchmark-conversion")
