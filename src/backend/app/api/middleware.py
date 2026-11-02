"""Compatibility alias; implementation lives in api.middleware."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.middleware")
