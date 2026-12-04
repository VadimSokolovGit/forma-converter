"""Compatibility alias; implementation lives in api.main."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.main")
