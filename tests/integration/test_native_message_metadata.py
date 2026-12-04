"""Native grants and persistent saving keep legacy contracts plus coded metadata."""

import pytest
from forma_desktop.bridge import DesktopApi
from forma_desktop.inputs import InputService
from forma_desktop.results import ResultError, ResultService

from app.errors import ConversionError
from tests.fixtures.jobs import submit


def test_result_error_retains_valueerror_and_legacy_args():
    error = ResultError("legacy detail", code="result_file_invalid")
    assert isinstance(error, (ValueError, ConversionError))
    assert isinstance(error, ValueError) and isinstance(error, ConversionError)
    assert error.args == ("legacy detail",)
    assert str(error) == "legacy detail"


def test_registration_keeps_legacy_rows_names_and_separate_causes(tmp_path):
    unknown = tmp_path / "Настройки.unknown"
    unknown.write_bytes(b"not a known format")
    empty = tmp_path / "Готово.png"
    empty.touch()
    missing = tmp_path / "missing.png"
    result = InputService(None).register([str(unknown), str(empty), str(missing)])
    assert not result["files"]
    assert len(result["errors"]) == len(result["error_details"]) == 3
    assert [entry["name"] for entry in result["error_details"]] == [unknown.name, empty.name, missing.name]
    for index, entry in enumerate(result["error_details"]):
        assert entry["error_index"] == index
        assert entry["message"] == result["errors"][index]
        assert entry["message_info"]["code"] == "native_file_rejected"
    causes = [entry["message_info"]["parameters"]["detail_info"] for entry in result["error_details"]]
    assert [cause["code"] for cause in causes] == [
        "native_extension_required",
        "native_file_limit",
        "native_file_missing",
    ]
    assert causes[1]["parameters"]["maximum"] > 0
    assert result["errors"][0] == "«Настройки.unknown»: Добавьте поддерживаемое расширение к имени файла."


def test_saved_error_metadata_survives_restart_and_clears_after_success(client, tmp_path, png, monkeypatch):
    storage, folder = tmp_path / "profile", tmp_path / "results"
    service = ResultService(client.app.state.store, storage, folder)
    original = service._copy

    def denied(*args):
        raise PermissionError("private OS detail")

    monkeypatch.setattr(service, "_copy", denied)
    client.app.state.store.on_completed = service.on_completed
    job = submit(client, [("Настройки.png", png)], "jpg")
    assert job["status"] == "done"
    saved = service.saved_jobs([job["id"]])[job["id"]]
    assert saved["error_info"] == {"code": "result_save_failed", "parameters": {}}
    restored = ResultService(client.app.state.store, storage, folder)
    assert restored.saved_jobs([job["id"]])[job["id"]] == saved
    monkeypatch.setattr(service, "_copy", original)
    service.save_job(job["id"])
    saved = service.saved_jobs([job["id"]])[job["id"]]
    assert saved["error"] is None
    assert "error_info" not in saved
    assert saved["files"]


def test_result_wrapper_preserves_underlying_pin_failure(client, tmp_path, png, monkeypatch):
    service = ResultService(client.app.state.store, tmp_path / "profile", tmp_path / "results")
    job = submit(client, [("photo.png", png)], "jpg")

    def reject(identifier):
        raise ConversionError("legacy pin detail", code="result_not_ready")

    monkeypatch.setattr(client.app.state.store, "acquire_download", reject)
    with pytest.raises(ResultError) as error:
        service.save_job(job["id"])
    assert error.value.error_info == {"code": "result_not_ready", "parameters": {}}
    result = DesktopApi(service).save_job(job["id"])
    assert result == {"ok": False, "error": "legacy pin detail", "error_info": error.value.error_info}
