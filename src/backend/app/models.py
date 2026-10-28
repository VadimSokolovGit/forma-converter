from typing import Literal

from pydantic import BaseModel, Field


class PdfPageEdit(BaseModel):
    index: int = Field(ge=0, le=2000)
    rotation: Literal[0, 90, 180, 270] = 0


class Options(BaseModel):
    input_rotations: list[Literal[0, 90, 180, 270]] = Field(default_factory=list, max_length=20)
    rotation: Literal[0, 90, 180, 270] = 0
    operation: Literal["convert", "compress", "pack", "extract", "pdfedit"] = "convert"
    pdf_pages: list[PdfPageEdit] | None = Field(default=None, max_length=2000)
    pdf_split: bool = False
    pdf_searchable: bool = False
    compression_level: Literal["fast", "balanced", "small"] = "balanced"
    color_profile: Literal["preserve", "srgb", "remove"] = "preserve"
    photo_metadata: Literal["preserve", "no_gps", "remove"] = "no_gps"
    photo_background: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    quality: int = Field(default=90, ge=20, le=100)
    dpi: int = Field(default=150, ge=72, le=300)
    merge: bool = False
    max_side: int | None = Field(default=None, ge=16, le=8000)
    ocr_language: Literal["rus+eng", "rus", "eng"] = "rus+eng"
    ocr_mode: Literal["auto", "always", "off"] = "auto"
    ocr_profile: Literal["quality", "fast"] = "quality"
    video_mode: Literal["auto", "copy", "encode"] = "auto"
    video_speed: Literal["fast", "balanced", "quality"] = "balanced"
    sheet_mode: Literal["single", "all"] = "single"
    sheet_name: str | None = Field(default=None, max_length=31)
    csv_delimiter: Literal[",", ";", "\t", "|"] = ","
    csv_encoding: Literal["utf-8-sig", "utf-8", "cp1251", "utf-16"] = "utf-8-sig"
    video_encoder: Literal["cpu", "auto"] = "cpu"
    audio_bitrate: int = Field(default=192, ge=32, le=320)
    video_max_height: int | None = Field(default=None, ge=144, le=4320)
    video_fps: int | None = Field(default=None, ge=1, le=120)


class InputFailure(BaseModel):
    index: int
    message: str
    action: str
    code: str


class OutputFile(BaseModel):
    id: str
    name: str
    size: int
    source_index: int | None = None
    source_page: int | None = None


class InputProgress(BaseModel):
    index: int
    status: Literal["queued", "running", "converted", "done", "failed", "cancelled", "skipped"] = "queued"
    progress: int | None = None
    message: str = "Ожидает обработки"
    input_size: int = 0
    output_size: int | None = None
    started_at: float | None = None
    finished_at: float | None = None
    media_elapsed: float | None = None
    media_duration: float | None = None
    eta_seconds: float | None = None


class Job(BaseModel):
    id: str
    status: str = "queued"
    progress: int = 0
    target: str
    names: list[str]
    created_at: float
    message: str = "В очереди"
    outputs: list[OutputFile] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    failures: list[InputFailure] = Field(default_factory=list)
    input_progress: list[InputProgress] = Field(default_factory=list)
    error: str | None = None
    error_action: str | None = None
    error_code: str | None = None
    phase: str = "queued"
    progress_indeterminate: bool = False
    retry_available: bool = False
    retry_of: str | None = None
    options: Options = Field(default_factory=Options)
    local_input: bool = False
    input_retained: bool = False
    input_size: int = 0
    output_size: int = 0
    started_at: float | None = None
    finished_at: float | None = None
    queue_position: int | None = None
