"""Compatibility alias; implementation lives in api.presets."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.presets")
