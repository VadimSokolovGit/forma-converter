"""Stable web launcher: python src/backend/run.py."""

import importlib
import sys

if __name__ == "__main__":
    from api.web import main

    main()
else:
    sys.modules[__name__] = importlib.import_module("api.web")
