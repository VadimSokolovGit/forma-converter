"""Compatibility alias; implementation lives in desktop.macos_services."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.macos_services")
