"""Compatibility alias; implementation lives in api.uploads."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.uploads")
