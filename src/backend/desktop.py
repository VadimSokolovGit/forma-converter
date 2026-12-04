"""Stable script entrypoint: python src/backend/desktop.py."""

import importlib
import sys

if __name__ == "__main__":
    from desktop.launcher import main

    raise SystemExit(main())
else:
    sys.modules[__name__] = importlib.import_module("desktop.launcher")
