import io
from pathlib import Path

import pytest
from forma_desktop.bridge import DesktopApi
from forma_desktop.results import ResultError, ResultService
from PIL import Image

from tests.fixtures.jobs import result_bytes, submit


def service_for(client, tmp_path):
    service = ResultService(client.app.state.store, tmp_path / "profile", tmp_path / "results")
    client.app.state.store.on_completed = service.on_completed
    return service


def test_automatic_save_survives_job_deletion(client, tmp_path, png):
    service = service_for(client, tmp_path)
    job = submit(client, [("Фото.png", png)], "jpg")
    assert job["status"] == "done", job
    saved = service.saved_file(job["id"], "0000")
    assert saved.read_bytes() == result_bytes(client, job)
    with Image.open(saved) as image:
        assert image.format == "JPEG"
    client.app.state.store.delete(job["id"])
    assert saved.is_file()  # Очистка временной истории не удаляет постоянную копию.
    assert service.saved_file(job["id"], "0000") == saved


def test_existing_names_and_repeated_save_do_not_overwrite(client, tmp_path, png):
    service = service_for(client, tmp_path)
    folder = tmp_path / "results"
    folder.mkdir()
    original = folder / "Фото.jpg"
    original.write_bytes(b"existing user file")
    job = submit(client, [("Фото.png", png), ("Фото.png", png)], "jpg")
    assert job["status"] == "done"
    first = service.saved_file(job["id"], "0000")
    second = service.saved_file(job["id"], "0001")
    assert first.name == "Фото (2).jpg" and second.name == "Фото (3).jpg"
    service.save_job(job["id"])
    assert len(list(folder.iterdir())) == 3
    assert original.read_bytes() == b"existing user file"


def test_preferences_and_saved_files_survive_restart(client, tmp_path, png):
    service = service_for(client, tmp_path)
    chosen = tmp_path / "Другая папка"
    chosen.mkdir()
    service.choose_folder(chosen)
    job = submit(client, [("Фото.png", png)], "jpg")
    service.set_auto_save(False)
    restored = ResultService(client.app.state.store, tmp_path / "profile")
    assert restored.settings() == {"folder": str(chosen), "auto_save": False}
    assert Path(restored.saved_jobs([job["id"]])[job["id"]]["files"]["0000"]).parent == chosen


def test_manual_save_and_deleted_result_recovery(client, tmp_path, png):
    service = service_for(client, tmp_path)
    service.set_auto_save(False)
    job = submit(client, [("Фото.png", png)], "jpg")
    assert not (tmp_path / "results").exists()
    saved = service.saved_file(job["id"], "0000")  # «Открыть» сначала сохраняет файл.
    saved.unlink()
    assert not service.saved_jobs([job["id"]])[job["id"]]["files"]
    service.save_job(job["id"])
    assert saved.is_file()


def test_save_failure_does_not_fail_conversion(client, tmp_path, png, monkeypatch):
    service = service_for(client, tmp_path)

    def broken(*arguments):
        raise PermissionError("read-only destination")

    monkeypatch.setattr(service, "_copy", broken)
    job = submit(client, [("Фото.png", png)], "jpg")
    assert job["status"] == "done", job
    assert result_bytes(client, job)
    assert service.saved_jobs([job["id"]])[job["id"]]["error"]


def test_native_bridge_only_opens_known_results(client, tmp_path, png, monkeypatch):
    import forma_desktop.bridge as bridge

    service = service_for(client, tmp_path)
    service.set_auto_save(False)
    job = submit(client, [("Фото.png", png)], "jpg")
    calls = []
    monkeypatch.setattr(bridge, "open_file", lambda path: calls.append(("open", path)))
    monkeypatch.setattr(bridge, "reveal_file", lambda path: calls.append(("show", path)))
    native = DesktopApi(service)
    assert native.open_file(job["id"], "0000")["ok"]
    assert native.show_file(job["id"], "0000")["ok"]
    assert calls[0][1] == calls[1][1] == tmp_path / "results/Фото.jpg"
    assert not native.open_file("../../secret", "0000")["ok"]
    assert not native.open_file(job["id"], "../../secret")["ok"]
    assert len(calls) == 2


def test_cannot_choose_temporary_job_folder(client, tmp_path):
    service = service_for(client, tmp_path)
    with pytest.raises(ResultError):
        service.choose_folder(client.app.state.store.root)


def test_auto_save_finishes_before_job_is_done(client, tmp_path, png, monkeypatch):
    service = service_for(client, tmp_path)
    statuses = []
    original = service._copy

    def copy(source, folder, name):
        statuses.append(next(iter(client.app.state.store.jobs.values())).status)
        return original(source, folder, name)

    monkeypatch.setattr(service, "_copy", copy)
    job = submit(client, [("Фото.png", png)], "jpg")
    assert job["status"] == "done" and statuses == ["running"]


def test_save_copies_bytes_instead_of_moving(client, tmp_path, png):
    service = service_for(client, tmp_path)
    job = submit(client, [("Фото.png", png)], "jpg")
    saved = service.saved_file(job["id"], "0000")
    with Image.open(io.BytesIO(result_bytes(client, job))) as temporary:
        with Image.open(saved) as permanent:
            assert temporary.size == permanent.size
