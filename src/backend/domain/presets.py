"""Preset intent and serialized model, independent of its storage."""

from pydantic import BaseModel, Field, field_validator

from domain.errors import ConversionError
from domain.formats import GROUPS
from domain.settings import Options


class PresetInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    target: str
    options: Options = Field(default_factory=Options)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Введите название профиля без управляющих символов.")
        return value

    @field_validator("target")
    @classmethod
    def known_target(cls, value):
        if value not in {ext for _, extensions in GROUPS.values() for ext in extensions}:
            raise ValueError("Неизвестный формат профиля.")
        return value


class Preset(PresetInput):
    id: str


def validate_new_preset(presets, value):
    if any(item.name.casefold() == value.name.casefold() for item in presets):
        raise ConversionError(
            "Профиль с таким названием уже есть. Введите другое название.", code="preset_name_exists"
        )
    if len(presets) >= 30:
        raise ConversionError(
            "Можно сохранить до 30 профилей. Удалите ненужный профиль.", code="preset_limit"
        )


