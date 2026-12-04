"""Compatibility alias; implementation lives in desktop.inputs."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module("desktop.inputs")
