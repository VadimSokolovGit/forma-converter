"""Compatibility alias; implementation lives in api.archives."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.archives")
