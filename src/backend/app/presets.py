"""User presets persist independently of expiring jobs and WebView sessions."""

import json
import threading
import uuid
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from app.errors import ConversionError
from app.formats import GROUPS
from app.models import Options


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


class PresetStore:
    def __init__(self, storage: Path):
        self.path = storage / "presets.json"
        self.lock = threading.RLock()

    def list(self):
        with self.lock:
            if not self.path.exists():
                return []
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, list) or len(data) > 30:
                    raise ValueError("Invalid preset list")
                return [Preset.model_validate(item) for item in data]
            except (ValueError, TypeError) as exc:
                raise ConversionError(
                    "Не удалось прочитать профили. Проверьте файл настроек presets.json.",
                    code="preset_read_failed",
                ) from exc

    def _write(self, presets):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([item.model_dump() for item in presets], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def save(self, value):
        with self.lock:
            presets = self.list()
            if any(item.name.casefold() == value.name.casefold() for item in presets):
                raise ConversionError(
                    "Профиль с таким названием уже есть. Введите другое название.", code="preset_name_exists"
                )
            if len(presets) >= 30:
                raise ConversionError(
                    "Можно сохранить до 30 профилей. Удалите ненужный профиль.", code="preset_limit"
                )
            preset = Preset(id=uuid.uuid4().hex, **value.model_dump())
            self._write([*presets, preset])
            return preset

    def delete(self, identifier):
        with self.lock:
            presets = self.list()
            remaining = [item for item in presets if item.id != identifier]
            if len(remaining) == len(presets):
                return False
            self._write(remaining)
            return True
