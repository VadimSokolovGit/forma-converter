"""Compatibility alias; implementation lives in api.editors."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.editors")
