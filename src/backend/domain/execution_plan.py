"""Derived scheduler values, never part of saved user settings."""

from typing import Annotated

from pydantic import BaseModel, Field

from domain.input_files import InputFile


class ExecutionPlan(BaseModel):
    files: list[InputFile] = Field(default_factory=list, max_length=20)
    input_targets: list[Annotated[int, Field(ge=1024, le=32 * 1024**3)]] = Field(
        default_factory=list, max_length=20
    )

    def select(self, indices: list[int]) -> "ExecutionPlan":
        return ExecutionPlan(
            files=[self.files[i] for i in indices] if self.files else [],
            input_targets=[self.input_targets[i] for i in indices] if self.input_targets else [],
        )
