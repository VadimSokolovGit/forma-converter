"""Application and distribution version, including frozen desktop builds."""

from pathlib import Path

__version__ = Path(__file__).with_name("VERSION").read_text("utf-8").strip()
