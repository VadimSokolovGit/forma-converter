import json

from bootstrap import PresetStore
from domain.models import Job
from domain.presets import Preset


def test_old_history_and_presets_keep_user_values_but_discard_derived_plan(tmp_path):
    legacy = dict(
        quality=73,
        input_rotations=[180],
        archive_selections=[["a.txt"]],
        compression_input_targets=[5000],
        compression_total_bytes=6000,
    )
    job = Job.model_validate(dict(id="legacy", target="png", names=["a.jpg"], created_at=1, options=legacy))
    preset = Preset.model_validate(dict(id="legacy", name="Saved", target="png", options=legacy))
    (tmp_path / "presets.json").write_text(json.dumps([preset.model_dump()]), encoding="utf-8")
    restored = PresetStore(tmp_path).list()[0]
    for options in [job.options, restored.options]:
        assert options.quality == 73
        assert options.input_rotations == [180]
        assert options.archive_selections == [["a.txt"]]
        assert options.compression_total_bytes == 6000
        assert "compression_input_targets" not in options.model_dump()

