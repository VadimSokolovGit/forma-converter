"""Compatibility alias; implementation lives in desktop.instance."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.instance")
