"""Profile scenarios with atomic validation and an injected identifier source."""

from collections.abc import Callable

from domain.presets import Preset, PresetInput, validate_new_preset

from services.ports import PresetRepository


class PresetService:
    def __init__(self, repository: PresetRepository, new_id: Callable[[], str]):
        self.repository = repository
        self.new_id = new_id

    def list(self):
        return self.repository.list()

    def save(self, value):
        value = PresetInput.model_validate(value)
        with self.repository.lock:
            presets = self.repository.list()
            validate_new_preset(presets, value)
            preset = Preset(id=self.new_id(), **value.model_dump())
            self.repository.write([*presets, preset])
            return preset

    def delete(self, identifier):
        with self.repository.lock:
            presets = self.repository.list()
            remaining = [item for item in presets if item.id != identifier]
            if len(remaining) == len(presets):
                return False
            self.repository.write(remaining)
            return True
