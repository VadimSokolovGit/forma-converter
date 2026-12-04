
import pytest
from domain.errors import RuleError
from domain.execution_plan import ExecutionPlan
from domain.settings import Options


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
    with pytest.raises(RuleError):
        Options(**options).grouped().validate_operation(target, count)


def test_inactive_profile_settings_retained_and_plan_separate():
    options = Options(video_fps=24, sheet_name="Saved sheet", compression_total_bytes=1024)
    options.grouped().validate_operation("jpg", 3)
    assert options.grouped().to_legacy().sheet_name == "Saved sheet"
    plan = ExecutionPlan(input_targets=[1024, 2048, 4096])
    assert plan.select([2, 0]).input_targets == [4096, 1024]
    assert "input_targets" not in options.model_dump()
