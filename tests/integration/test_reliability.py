import asyncio
import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from forma_desktop.results import ResultService
from PIL import Image
from pypdf import PdfWriter

from app import preview
from app.converters import media
from app.converters.process import run
from app.dependencies import ffmpeg
from app.errors import ConversionError
from app.jobs import JobStore
from app.models import Options
from app.timeouts import MEDIA_TIMEOUT, ProgressWatchdog, operation_timeout
from tests.fixtures.jobs import result_bytes, submit, wait_job


def test_partial_batch_preserves_outputs_and_retries_only_errors(client, png):
    job = submit(client, [("good.png", png), ("broken.png", b"bad"), ("other.png", png)], "jpg")
    assert job["status"] == "partial" and job["retry_available"], job
    assert [item["source_index"] for item in job["outputs"]] == [0, 2]
    assert [item["index"] for item in job["failures"]] == [1]
    assert job["failures"][0]["action"]
    with Image.open(io.BytesIO(result_bytes(client, job))) as image:
        assert image.size == (96, 64)
    assert client.get(f"/api/jobs/{job['id']}/download").status_code == 200
    assert client.get(f"/api/jobs/{job['id']}/files/0000/preview").status_code == 200
    response = client.post(f"/api/jobs/{job['id']}/retry")
    retried = wait_job(client, response.json()["id"])
    assert retried["names"] == ["broken.png"] and retried["status"] == "failed"
    store = JobStore(client.app.state.store.root)
    try:
        assert store.get(job["id"]).status == "partial"
        assert store.get(job["id"]).retry_available
    finally:
        store.close()


def test_merge_failure_does_not_publish_incomplete_pdf(client, png):
    job = submit(client, [("good.png", png), ("bad.png", b"bad")], "pdf", '{"merge":true}')
    assert job["status"] == "failed" and not job["outputs"]


def test_expiry_starts_after_completion_and_pins_prevent_cleanup(client, png):
    job = submit(client, [("image.png", png)], "jpg")
    store = client.app.state.store
    store.update(job["id"], created_at=time.time() - 10000)
    store.cleanup()
    assert store.get(job["id"])
    store.acquire_download(job["id"])
    try:
        store.update(job["id"], finished_at=time.time() - 10000)
        store.cleanup()
        assert store.get(job["id"])
    finally:
        store.release_download(job["id"])
    store.cleanup()
    assert store.get(job["id"]) is None


def test_manual_save_does_not_block_other_job_operations(client, png, tmp_path, monkeypatch):
    job = submit(client, [("image.png", png)], "jpg")
    store = client.app.state.store
    results = ResultService(store, tmp_path / "preferences", tmp_path / "saved")
    started, proceed = threading.Event(), threading.Event()
    original = results._copy

    def slow_copy(*args):
        started.set()
        assert proceed.wait(5)
        return original(*args)

    monkeypatch.setattr(results, "_copy", slow_copy)
    with ThreadPoolExecutor(max_workers=2) as pool:
        saving = pool.submit(results.save_job, job["id"])
        assert started.wait(3)
        try:
            other = pool.submit(store.list_jobs)
            assert other.result(timeout=1)
            assert store._downloads[job["id"]] == 1
            with pytest.raises(ConversionError):
                store.delete(job["id"])
        finally:
            proceed.set()
        assert saving.result(timeout=3)["files"]
    assert not store._downloads


def test_preview_pin_released_on_success_and_failure(client, png, monkeypatch):
    job = submit(client, [("image.png", png)], "jpg")
    store = client.app.state.store
    original = preview.from_path

    def inspect_pin(*args):
        assert store._downloads.get(job["id"]) == 1
        store.update(job["id"], finished_at=time.time() - 10000)
        store.cleanup()
        assert store.get(job["id"])
        return original(*args)

    monkeypatch.setattr(preview, "from_path", inspect_pin)
    url = f"/api/jobs/{job['id']}/files/0000/preview"
    assert client.get(url).status_code == 200
    assert not store._downloads
    monkeypatch.setattr(preview, "from_path", lambda *args: (_ for _ in ()).throw(ConversionError("bad")))
    assert client.get(url).status_code == 400
    assert not store._downloads


def test_download_response_releases_pin_even_if_transfer_fails(client, png):
    from app.api.files import download_file

    job = submit(client, [("image.png", png)], "jpg")
    store = client.app.state.store
    request = type("Request", (), {"app": client.app})()
    response = download_file(request, job["id"], "0000")
    assert store._downloads[job["id"]] == 1

    async def fail(message):
        raise ConnectionError("disconnected")

    async def receive():
        await asyncio.sleep(10)
        return {"type": "http.disconnect"}

    with pytest.raises(ConnectionError):
        asyncio.run(response({"type": "http", "method": "GET", "headers": []}, receive, fail))
    assert not store._downloads


def test_pdf_page_cache_avoids_full_file_reads_and_invalidates_changes(tmp_path, monkeypatch):
    path = tmp_path / "document.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    with path.open("wb") as stream:
        writer.write(stream)
    original = preview._render
    calls = []

    def render(content, *args):
        assert content == path
        calls.append(args)
        return original(content, *args)

    monkeypatch.setattr(preview, "_render", render)
    monkeypatch.setattr(type(path), "read_bytes", lambda _: pytest.fail("PDF must be opened from disk"))
    assert preview.from_path(path, 0, 2) == preview.from_path(path, 0, 2)
    assert len(calls) == 1
    preview.from_path(path, 0, 3)
    assert len(calls) == 2
    with path.open("ab") as stream:
        stream.write(b"\n% changed")
    preview.from_path(path, 0, 2)
    assert len(calls) == 3


def test_third_preview_waits_for_capacity_instead_of_error(png):
    with ThreadPoolExecutor(max_workers=1) as pool:
        with preview._slots, preview._slots:
            future = pool.submit(preview.create, png, "png")
            time.sleep(0.05)
            assert not future.done()
        assert future.result(timeout=3)["kind"] == "image"


def test_long_media_progress_is_allowed_but_stall_is_stopped(tmp_path, monkeypatch):
    current = [0.0]
    monkeypatch.setattr("app.timeouts.time.monotonic", lambda: current[0])
    watchdog = ProgressWatchdog()
    for index in range(1, 20):
        current[0] += 120
        watchdog.observe(0, index / 20)
        watchdog.check()
    # A CPU fallback or a new conversion stage can legitimately restart its counter.
    current[0] += 550
    watchdog.observe(0, 0)
    watchdog.check()
    current[0] += 550
    watchdog.observe(0, .1)
    watchdog.check()
    current[0] += 601
    watchdog.observe(0, .1)  # Heartbeats with unchanged progress cannot hide a stall.
    with pytest.raises(ConversionError, match="Нет продвижения"):
        watchdog.check()
    source = tmp_path / "video.mp4"
    source.write_bytes(b"unused")
    assert operation_timeout(source, "mkv") == MEDIA_TIMEOUT > 600


def test_partial_success_autosaves_only_valid_outputs(client, png, tmp_path):
    store = client.app.state.store
    service = ResultService(store, tmp_path / "profile", tmp_path / "saved")
    store.on_completed = service.on_completed
    job = submit(client, [("a.png", png), ("b.png", b"bad")], "jpg")
    assert job["status"] == "partial"
    assert len(service.saved_jobs([job["id"]])[job["id"]]["files"]) == 1


def test_media_height_fps_and_audio_bitrate_affect_actual_output(tmp_path):
    source, output = tmp_path / "source.mp4", tmp_path / "small.webm"
    run(
        [
            ffmpeg(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x240:r=30:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            str(source),
        ]
    )
    # Compatible automatic mode must honor transforms instead of copying unchanged streams.
    options = Options(video_mode="auto", video_max_height=144, video_fps=12, audio_bitrate=64)
    media.convert(source, output, "webm", options)
    probe = run([ffmpeg(), "-hide_banner", "-i", str(output)], check=False).stderr.decode()
    assert "192x144" in probe and "12 fps" in probe
    audio = tmp_path / "audio.mp3"
    media.convert(source, audio, "mp3", options)
    probe = run([ffmpeg(), "-hide_banner", "-i", str(audio)], check=False).stderr.decode()
    assert "64 kb/s" in probe


def test_legacy_options_and_lossless_audio_keep_compatible_defaults():
    assert Options().audio_bitrate == 192
    assert media.audio_arguments("flac", Options(audio_bitrate=64)) == ["-c:a", "flac"]
