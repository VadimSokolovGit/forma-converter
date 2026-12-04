"""Compatibility alias; implementation lives in desktop.server."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.server")
