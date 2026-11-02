"""Compatibility module alias; one canonical implementation and shared state."""

import importlib
import sys

sys.modules[__name__] = importlib.import_module('infrastructure.engines.converters.input_rotation')
