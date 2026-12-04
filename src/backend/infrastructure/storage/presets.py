"""User presets persist independently of expiring jobs and WebView sessions."""

import json
import threading
from pathlib import Path

from domain.errors import ConversionError
from domain.presets import Preset as Preset
from domain.presets import PresetInput as PresetInput


class JsonPresetRepository:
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

    def write(self, presets):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([item.model_dump() for item in presets], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

