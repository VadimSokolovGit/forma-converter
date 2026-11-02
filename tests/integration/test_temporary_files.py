import base64
import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import psutil
import pytest
from forma_desktop.inputs import InputService

from app.converters import worker
from app.errors import ConversionError
from app.jobs import JobStore
from app.temporary_files import cleanup_workspaces, temporary_directory, workspace_lease
from tests.fixtures.jobs import wait_job


def edited(service, tmp_path, png):
    original = tmp_path / "original.png"
    original.write_bytes(png)
    identifier = service.register([str(original)])["files"][0]["nativeId"]
    result = service.editor_save(identifier, "data:image/png;base64," + base64.b64encode(png).decode())
    path = service.files[result["nativeId"]]["path"]
    from pathlib import Path

    return original, result["nativeId"], Path(path)


def test_release_deletes_only_owned_copy_after_last_grant(client, tmp_path, png):
    service = InputService(client.app.state.store)
    original, identifier, path = edited(service, tmp_path, png)
    other = service.register([str(path)])["files"][0]["nativeId"]
    unknown = path.parent / "user.png"
    unknown.write_bytes(png)
    service.release([identifier])
    assert path.exists()
    service.release([other])
    assert not path.exists()
    assert original.read_bytes() == unknown.read_bytes() == png


def test_active_reader_protects_copy_after_grant_release(client, tmp_path, png, monkeypatch):
    service = InputService(client.app.state.store)
    original, identifier, path = edited(service, tmp_path, png)
    import app.image_editor as editor

    source = editor.source
    started, release = threading.Event(), threading.Event()

    def blocked(*args):
        started.set()
        assert release.wait(10)
        return source(*args)

    monkeypatch.setattr(editor, "source", blocked)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(service.editor_source, identifier)
        try:
            assert started.wait(5)
            service.release([identifier])
            client.app.state.store.cleanup()
            assert path.exists()
        finally:
            release.set()
        assert future.result()["width"] == 96
    assert not path.exists()
    assert original.read_bytes() == png


def test_job_and_recovery_protect_copy_until_history_deleted(client, tmp_path, png, monkeypatch):
    store = client.app.state.store
    service = InputService(store)
    original_path, identifier, path = edited(service, tmp_path, png)
    started, release = threading.Event(), threading.Event()
    convert = worker.convert_many

    def blocked(*args):
        started.set()
        assert release.wait(10)
        return convert(*args)

    monkeypatch.setattr(worker, "convert_many", blocked)
    job = service.convert([identifier], "jpg", {})
    try:
        assert started.wait(5)
        service.release([identifier])
        store.cleanup()
        assert path.exists()
    finally:
        release.set()
    assert wait_job(client, job["id"])["status"] == "done"
    store.close()
    recovered = JobStore(store.root)
    try:
        assert path.exists()
        assert recovered.get(job["id"]) is not None
        recovered.delete(job["id"])
        assert not path.exists()
    finally:
        recovered.close()
    assert original_path.read_bytes() == png


def test_restart_cleans_orphan_from_old_editor_without_touching_other_files(tmp_path, png):
    folder = tmp_path / "edited-inputs"
    folder.mkdir()
    orphan = folder / (uuid.uuid4().hex + ".png")
    orphan.write_bytes(png)
    user = folder / "my-photo.png"
    user.write_bytes(png)
    store = JobStore(tmp_path / "jobs")
    try:
        assert not orphan.exists()
        assert user.read_bytes() == png
    finally:
        store.close()


def test_failed_registration_does_not_leak_new_editor_copy(client, tmp_path, png):
    store = client.app.state.store
    service = InputService(store)
    original = tmp_path / "photo.png"
    original.write_bytes(png)
    identifier = service.register([str(original)])["files"][0]["nativeId"]
    record = service.files[identifier]
    service.files.update({f"occupied-{index}": record for index in range(200)})
    with pytest.raises(ConversionError):
        service.editor_save(identifier, "data:image/png;base64," + base64.b64encode(png).decode())
    assert not list(store.temporary.root.glob("*.png"))
    assert original.read_bytes() == png


def test_workspace_cleanup_preserves_live_owner_and_unknown_directories(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    with workspace_lease(live):
        os.utime(live, (time.time() - 7200,) * 2)
        cleanup_workspaces(tmp_path, grace_seconds=0)
        assert live.exists()
    dead = tmp_path / "dead"
    dead.mkdir()
    (dead / ".forma-owner-dead.json").write_text(
        json.dumps({"pid": os.getpid(), "started": psutil.Process().create_time() - 100}), encoding="utf-8"
    )
    unknown = tmp_path / "unowned"
    unknown.mkdir()
    cleanup_workspaces(tmp_path, grace_seconds=0)
    assert not dead.exists()
    assert unknown.exists() and live.exists()


def test_managed_workspace_removed_on_exception(tmp_path):
    try:
        with temporary_directory(dir=tmp_path) as folder:
            from pathlib import Path

            path = Path(folder)
            assert list(path.glob(".forma-owner-*.json"))
            raise RuntimeError("interrupted")
    except RuntimeError:
        pass
    assert not path.exists()
