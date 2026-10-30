import json

import pytest

from app.errors import PreparationError
from app.execution_plan import ExecutionPlan
from app.models import Job, Options
from app.presets import Preset, PresetStore


def test_all_flat_user_fields_roundtrip_through_groups():
    options = Options(
        quality=77,
        max_side=1200,
        color_profile="srgb",
        photo_metadata="preserve",
        photo_background="#abc123",
        rotation=270,
        input_rotations=[90, 180],
        operation="pdfedit",
        pdf_pages=[dict(index=2, rotation=90)],
        pdf_split=True,
        pdf_searchable=True,
        dpi=300,
        ocr_language="eng",
        ocr_profile="fast",
        ocr_mode="always",
        archive_selections=[["a.txt"], None],
        archive_members=["b.txt"],
        compression_level="small",
        compression_target_bytes=2000,
        compression_total_bytes=4000,
        video_mode="encode",
        video_speed="quality",
        video_encoder="auto",
        audio_bitrate=128,
        video_max_height=720,
        video_fps=25,
        sheet_mode="all",
        sheet_name="Data",
        csv_delimiter=";",
        csv_encoding="cp1251",
    )
    grouped = options.grouped()
    assert grouped.images.quality == 77
    assert grouped.ocr.ocr_language == "eng"
    assert grouped.to_legacy().model_dump() == options.model_dump()
    assert set(Options.model_fields) == {
        field for name in type(grouped).model_fields for field in type(getattr(grouped, name)).model_fields
    }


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


@pytest.mark.parametrize(
    "options,target,count",
    [
        (dict(merge=True), "jpg", 1),
        (dict(operation="pdfedit"), "pdf", 2),
        (dict(operation="pdfedit", pdf_pages=[]), "pdf", 1),
        (dict(operation="compress", compression_total_bytes=1024), "zip", 2),
    ],
)
def test_incompatible_active_operation_rejected(options, target, count):
    with pytest.raises(PreparationError):
        Options(**options).grouped().validate_operation(target, count)


def test_inactive_profile_settings_retained_and_plan_separate():
    options = Options(video_fps=24, sheet_name="Saved sheet", compression_total_bytes=1024)
    options.grouped().validate_operation("jpg", 3)
    assert options.grouped().to_legacy().sheet_name == "Saved sheet"
    plan = ExecutionPlan(input_targets=[1024, 2048, 4096])
    assert plan.select([2, 0]).input_targets == [4096, 1024]
    assert "input_targets" not in options.model_dump()
