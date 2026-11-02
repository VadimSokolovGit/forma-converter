"""Compatibility alias; implementation lives in api.responses."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.responses")
