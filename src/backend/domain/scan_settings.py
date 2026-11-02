"""Scan editing intent without worker, process or file access."""

from typing import Literal

from pydantic import BaseModel, Field


class ScanSettings(BaseModel):
    auto_deskew: bool = True
    angle: float = Field(default=0, ge=-15, le=15)
    crop_margins: bool = False
    remove_shadows: bool = True
    contrast: bool = True
    mode: Literal["color", "gray", "bw"] = "color"


