import asyncio
import io
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from app.api.responses import ResultZipResponse
from app.converters import worker
from app.errors import ConversionError
from app.models import Job, OutputFile
from tests.fixtures.jobs import result_bytes, submit
from tests.fixtures.ocr_fixture import scan_image


def test_batch_launches_one_process_and_keeps_order(client, png, monkeypatch):
    launches = []
    original = worker.run

    def observe(*args, **kwargs):
        launches.append(args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(worker, "run", observe)
    job = submit(client, [("Первый.png", png), ("Второй.png", png)], "jpg")
    assert job["status"] == "done", job
    assert len(launches) == 1
    assert [item["name"] for item in job["outputs"]] == ["Первый.jpg", "Второй.jpg"]
    for index in range(2):
        with Image.open(io.BytesIO(result_bytes(client, job, index))) as image:
            assert image.size == (96, 64)


def test_batch_failure_publishes_successful_outputs(client, png):
    job = submit(client, [("Хороший.png", png), ("Повреждённый.png", b"bad")], "jpg")
    assert job["status"] == "partial" and job["retry_available"]
    assert [item["name"] for item in job["outputs"]] == ["Хороший.jpg"]
    assert [item["index"] for item in job["failures"]] == [1]
    assert result_bytes(client, job).startswith(b"\xff\xd8")


def test_ocr_batch_restores_working_directory(client):
    job = submit(client, [("Первый.png", scan_image()), ("Второй.png", scan_image())], "txt")
    assert job["status"] == "done", job
    for index in range(2):
        assert "Договор" in result_bytes(client, job, index).decode("utf-8")


def test_zip_is_lazy_cached_and_preserves_duplicate_names(client, png):
    job = submit(client, [("Фото.png", png), ("Фото.png", png)], "jpg")
    assert job["status"] == "done", job
    folder = client.app.state.store.root / job["id"]
    path = folder / "results.zip"
    assert not path.exists()
    first = client.get(f"/api/jobs/{job['id']}/download")
    assert first.status_code == 200
    with zipfile.ZipFile(io.BytesIO(first.content)) as archive:
        assert archive.namelist() == ["Фото.jpg", "2 — Фото.jpg"]
        assert archive.testzip() is None
        assert all(item.compress_type == zipfile.ZIP_STORED for item in archive.infolist())
        assert archive.read("Фото.jpg") == result_bytes(client, job)
    modified = path.stat().st_mtime_ns
    assert client.get(f"/api/jobs/{job['id']}/download").content == first.content
    assert path.stat().st_mtime_ns == modified
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200


def test_concurrent_archive_creation_protects_files_and_reuses_zip(client, png, monkeypatch):
    job = submit(client, [("Фото.png", png)], "jpg")
    store = client.app.state.store
    started, release = threading.Event(), threading.Event()
    original = zipfile.ZipFile.write
    calls = []

    def blocked(*args, **kwargs):
        calls.append(True)
        started.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "write", blocked)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(store.archive, job["id"])
        try:
            assert started.wait(5)
            second = pool.submit(store.archive, job["id"])
            # Other queue operations remain available while the ZIP is being built.
            assert store.get(job["id"]).status == "done"
            with pytest.raises(ConversionError, match="скачивания"):
                store.delete(job["id"])
        finally:
            release.set()
        assert first.result() == second.result()
    assert len(calls) == 1
    store.release_download(job["id"])
    store.release_download(job["id"])
    assert store.delete(job["id"])


def test_failed_zip_can_be_retried_without_leaking_download_lock(client, png, monkeypatch):
    job = submit(client, [("Фото.png", png)], "jpg")
    store = client.app.state.store
    original = zipfile.ZipFile.write

    def disk_full(*args, **kwargs):
        raise OSError("Disk full")

    monkeypatch.setattr(zipfile.ZipFile, "write", disk_full)
    assert client.get(f"/api/jobs/{job['id']}/download").status_code == 507
    assert not list((store.root / job["id"]).glob("results.zip*"))
    assert not store._downloads
    monkeypatch.setattr(zipfile.ZipFile, "write", original)
    assert client.get(f"/api/jobs/{job['id']}/download").status_code == 200
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200


def test_text_zip_uses_compression(client):
    store = client.app.state.store
    identifier = store.reserve()
    folder = store.root / identifier / "output"
    folder.mkdir()
    content = b"Hello world!\n" * 1000
    (folder / "0000.txt").write_bytes(content)
    store.jobs[identifier] = Job(
        id=identifier, target="txt", names=[], status="done", created_at=time.time(),
        outputs=[OutputFile(id="0000", name="Text.txt", size=len(content))],
    )
    response = client.get(f"/api/jobs/{identifier}/download")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.infolist()[0].compress_type == zipfile.ZIP_DEFLATED
        assert archive.read("Text.txt") == content


def test_interrupted_zip_response_releases_download(client, png):
    job = submit(client, [("Фото.png", png)], "jpg")
    store = client.app.state.store
    path = store.archive(job["id"])
    response = ResultZipResponse(path, store, job["id"])

    async def disconnected(*args):
        raise ConnectionError("Client disconnected")

    async def receive():
        await asyncio.Event().wait()

    with pytest.raises(ConnectionError):
        asyncio.run(response({"type": "http", "method": "GET", "extensions": {}, "headers": []},
                             receive, disconnected))
    assert not store._downloads
    assert store.delete(job["id"])
