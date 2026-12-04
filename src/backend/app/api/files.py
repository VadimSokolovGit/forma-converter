"""Compatibility alias; implementation lives in api.files."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.files")
