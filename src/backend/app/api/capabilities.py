"""Compatibility alias; implementation lives in api.capabilities."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.capabilities")
