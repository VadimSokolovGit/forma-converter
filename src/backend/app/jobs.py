"""Compatibility constructor exports from the composition root."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("bootstrap")
