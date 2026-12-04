from typing import Literal

from pydantic import BaseModel, Field, model_validator

from domain.input_files import InputFile, bind_files
from domain.job_status import JobStatus
from domain.settings import Options as Options
from domain.settings import PdfPageEdit as PdfPageEdit


class InputFailure(BaseModel):
    index: int
    message: str
    action: str
    code: str
    message_info: dict | None = None
    action_info: dict | None = None


class OutputFile(BaseModel):
    id: str
    name: str
    size: int
    source_index: int | None = None
    source_page: int | None = None
    source_id: str | None = None


class InputProgress(BaseModel):
    index: int
    status: Literal["queued", "running", "converted", "done", "failed", "cancelled", "skipped"] = "queued"
    progress: int | None = None
    message: str = "Ожидает обработки"
    message_info: dict | None = None
    input_size: int = 0
    output_size: int | None = None
    started_at: float | None = None
    finished_at: float | None = None
    media_elapsed: float | None = None
    media_duration: float | None = None
    eta_seconds: float | None = None


class Job(BaseModel):
    id: str
    status: JobStatus = JobStatus.QUEUED
    progress: int = 0
    target: str
    names: list[str]
    inputs: list[InputFile] = Field(default_factory=list)
    created_at: float
    message: str = "В очереди"
    message_info: dict | None = None
    outputs: list[OutputFile] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    warning_details: list[dict] = Field(default_factory=list)
    failures: list[InputFailure] = Field(default_factory=list)
    input_progress: list[InputProgress] = Field(default_factory=list)
    error: str | None = None
    error_action: str | None = None
    error_code: str | None = None
    error_info: dict | None = None
    error_action_info: dict | None = None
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

    @model_validator(mode="after")
    def migrate_inputs(self):
        if not self.inputs:
            self.inputs = bind_files(self.names, self.options, self.id)
        if [item.name for item in self.inputs] != self.names:
            raise ValueError("Input records do not match job names")
        if len({item.id for item in self.inputs}) != len(self.inputs):
            raise ValueError("Duplicate input identity")
        return self
