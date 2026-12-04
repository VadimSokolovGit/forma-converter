"""Compatibility alias; implementation lives in api.errors."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.errors")
