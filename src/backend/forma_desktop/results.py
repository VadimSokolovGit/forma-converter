"""Compatibility alias; implementation lives in desktop.results."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.results")
