"""Compatibility alias; implementation lives in api.dependencies."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.dependencies")
