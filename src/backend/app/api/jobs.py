"""Compatibility alias; implementation lives in api.jobs."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("api.jobs")
