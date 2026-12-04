"""Compatibility alias; implementation lives in desktop.bridge."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.bridge")
