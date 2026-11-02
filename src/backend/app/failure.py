"""Compatibility module alias for pure failure classification."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("domain.failure")
