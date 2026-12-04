"""File identity and per-file intent, independent of batch position and paths."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field


class FileSettings(BaseModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    rotation: Literal[0, 90, 180, 270] = 0
    archive_members: list[str] | None = Field(default=None, max_length=2000)
    database_tables: list[Annotated[str, Field(min_length=1, max_length=1024)]] | None = Field(
        default=None, max_length=100
    )


class InputFile(FileSettings):
    name: str


def bind_files(names, options, namespace):
    if options.file_settings:
        if len(options.file_settings) != len(names):
            raise ValueError("File settings count does not match inputs")
        records = [
            InputFile(name=name, **settings.model_dump())
            for name, settings in zip(names, options.file_settings, strict=True)
        ]
    else:
        records = [
            InputFile(
                id=uuid5(NAMESPACE_URL, f"forma:{namespace}:{index}").hex,
                name=name,
                rotation=options.input_rotations[index]
                if index < len(options.input_rotations)
                else options.rotation,
                archive_members=options.archive_selections[index]
                if index < len(options.archive_selections)
                else options.archive_members,
            )
            for index, name in enumerate(names)
        ]
    if len({item.id for item in records}) != len(records):
        raise ValueError("Duplicate file identity")
    return records


def legacy_options(options, records):
    """Project bound records into the old public options format when needed."""
    return options.model_copy(
        deep=True,
        update={
            "file_settings": [FileSettings.model_validate(item.model_dump()) for item in records],
            "input_rotations": [item.rotation for item in records],
            "archive_selections": [
                list(item.archive_members) if item.archive_members is not None else None for item in records
            ],
        },
    )


@dataclass(frozen=True)
class ConversionInput:
    source: Path
    output: Path
    file: InputFile

    def __iter__(self):
        # Existing adapters/tests can still treat an item as (source, output).
        yield self.source
        yield self.output

    def __getitem__(self, index):
        return (self.source, self.output)[index]

    def __len__(self):
        return 2
