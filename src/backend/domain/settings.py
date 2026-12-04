"""User setting families and the explicit flat API/history compatibility adapter."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from domain.errors import RuleError
from domain.input_files import FileSettings


class PdfCrop(BaseModel):
    """Fractions of the source page as displayed, from its top-left corner."""

    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    width: float = Field(gt=0, le=1, allow_inf_nan=False)
    height: float = Field(gt=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def within_page(self):
        if self.x + self.width > 1 + 1e-9 or self.y + self.height > 1 + 1e-9:
            raise ValueError("Crop must remain inside the page")
        return self


class PdfPageEdit(BaseModel):
    index: int = Field(ge=0, le=2000)
    rotation: Literal[0, 90, 180, 270] = 0
    crop: PdfCrop | None = None


class InputSettings(BaseModel):
    file_settings: list[FileSettings] = Field(default_factory=list, max_length=20)
    input_rotations: list[Literal[0, 90, 180, 270]] = Field(default_factory=list, max_length=20)
    rotation: Literal[0, 90, 180, 270] = 0


class OperationSettings(BaseModel):
    operation: Literal["convert", "compress", "pack", "extract", "pdfedit"] = "convert"


class PdfSettings(BaseModel):
    pdf_pages: list[PdfPageEdit] | None = Field(default=None, max_length=2000)
    pdf_split: bool = False
    pdf_searchable: bool = False
    dpi: int = Field(default=150, ge=72, le=300)
    merge: bool = False


class ArchiveSettings(BaseModel):
    archive_members: list[str] | None = Field(default=None, max_length=2000)
    archive_selections: list[list[str] | None] = Field(default_factory=list, max_length=20)


class CompressionSettings(BaseModel):
    compression_level: Literal["fast", "balanced", "small"] = "balanced"
    compression_target_bytes: int | None = Field(default=None, ge=1024, le=32 * 1024**3)
    compression_total_bytes: int | None = Field(default=None, ge=1024, le=32 * 1024**3)


class ImageSettings(BaseModel):
    color_profile: Literal["preserve", "srgb", "remove"] = "preserve"
    photo_metadata: Literal["preserve", "no_gps", "remove"] = "no_gps"
    photo_background: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    quality: int = Field(default=90, ge=20, le=100)
    max_side: int | None = Field(default=None, ge=16, le=8000)


class OcrSettings(BaseModel):
    ocr_language: Literal["rus+eng", "rus", "eng"] = "rus+eng"
    ocr_mode: Literal["auto", "always", "off"] = "auto"
    ocr_profile: Literal["quality", "fast"] = "quality"


class VideoSettings(BaseModel):
    video_mode: Literal["auto", "copy", "encode"] = "auto"
    video_speed: Literal["fast", "balanced", "quality"] = "balanced"
    video_encoder: Literal["cpu", "auto"] = "cpu"
    audio_bitrate: int = Field(default=192, ge=32, le=320)
    video_max_height: int | None = Field(default=None, ge=144, le=4320)
    video_fps: int | None = Field(default=None, ge=1, le=120)


class SheetSettings(BaseModel):
    database_tables: list[Annotated[str, Field(min_length=1, max_length=1024)]] | None = Field(
        default=None, max_length=100
    )
    sheet_mode: Literal["single", "all"] = "single"
    sheet_name: str | None = Field(default=None, max_length=31)
    csv_delimiter: Literal[",", ";", "\t", "|"] = ","
    csv_encoding: Literal["utf-8-sig", "utf-8", "cp1251", "utf-16"] = "utf-8-sig"


class UserSettings(BaseModel):
    """Grouped user intent, independent of the scheduler execution plan."""

    inputs: InputSettings = Field(default_factory=InputSettings)
    task: OperationSettings = Field(default_factory=OperationSettings)
    pdf: PdfSettings = Field(default_factory=PdfSettings)
    archives: ArchiveSettings = Field(default_factory=ArchiveSettings)
    compression: CompressionSettings = Field(default_factory=CompressionSettings)
    images: ImageSettings = Field(default_factory=ImageSettings)
    ocr: OcrSettings = Field(default_factory=OcrSettings)
    video: VideoSettings = Field(default_factory=VideoSettings)
    sheets: SheetSettings = Field(default_factory=SheetSettings)

    def validate_operation(self, target: str, count: int) -> None:
        """Validate active operation semantics, retaining dormant profile settings."""
        operation = self.task.operation
        if self.pdf.merge and target != "pdf":
            raise RuleError("Объединение доступно только для PDF.", code="merge_pdf_only")
        if operation == "pdfedit":
            if target != "pdf" or count != 1:
                raise RuleError("Для редактора страниц выберите один PDF и выходной формат PDF.",
                                       code="pdf_editor_input")
            if self.pdf.pdf_pages is not None and not self.pdf.pdf_pages:
                raise RuleError("Оставьте хотя бы одну страницу.", code="pdf_pages_empty")
        if operation == "compress" and self.compression.compression_total_bytes is not None:
            if self.compression.compression_total_bytes < count * 1024:
                raise RuleError(f"Для {count} файлов нужен суммарный лимит от {count} КБ.",
                                       code="compression_total_minimum", parameters={"count": count})

    def to_legacy(self) -> "Options":
        values = {}
        for name in type(self).model_fields:
            values.update(getattr(self, name).model_dump())
        return Options.model_validate(values)


class Options(
    InputSettings,
    OperationSettings,
    PdfSettings,
    ArchiveSettings,
    CompressionSettings,
    ImageSettings,
    OcrSettings,
    VideoSettings,
    SheetSettings,
):
    """Flat compatibility DTO for existing clients, converters, profiles and history.

    Legacy compression_input_targets is intentionally ignored: it is a derived
    execution budget, which must be recomputed rather than trusted or persisted.
    """

    def grouped(self) -> UserSettings:
        values = self.model_dump()
        return UserSettings(
            inputs=InputSettings.model_validate(values),
            task=OperationSettings.model_validate(values),
            pdf=PdfSettings.model_validate(values),
            archives=ArchiveSettings.model_validate(values),
            compression=CompressionSettings.model_validate(values),
            images=ImageSettings.model_validate(values),
            ocr=OcrSettings.model_validate(values),
            video=VideoSettings.model_validate(values),
            sheets=SheetSettings.model_validate(values),
        )
