"""Compatibility alias; implementation lives in desktop.window."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.window")
