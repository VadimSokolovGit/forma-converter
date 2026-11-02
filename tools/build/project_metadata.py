"""Read release metadata without importing the application or its dependencies."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def application_version():
    value = (ROOT / "src/backend/infrastructure/VERSION").read_text("utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError(f"Invalid Forma version: {value!r}")
    return value


if __name__ == "__main__":
    print(application_version())
