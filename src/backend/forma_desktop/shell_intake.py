"""Compatibility alias; implementation lives in desktop.shell_intake."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.shell_intake")
