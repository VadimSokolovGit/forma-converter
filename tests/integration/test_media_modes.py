import subprocess

import pytest

from app.converters import media, media_probe
from app.converters.process import run
from app.dependencies import ffmpeg
from app.execution import take_warnings
from app.models import Options
from tests.fixtures.jobs import result_bytes, submit


@pytest.fixture
def video(tmp_path):
    source = tmp_path / "video.mp4"
    run(
        [
            ffmpeg(),
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=128x96:r=10:d=0.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:duration=0.5",
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:a",
            "-c:v",
            "libx264",
            "-crf",
            "30",
            "-c:a",
            "aac",
            "-metadata",
            "title=Forma streamcopy",
            "-shortest",
            str(source),
        ]
    )
    return source


def packet_hashes(path):
    result = run(
        [
            ffmpeg(),
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0",
            "-c",
            "copy",
            "-f",
            "streamhash",
            "-hash",
            "sha256",
            "-",
        ]
    )
    return result.stdout.decode().splitlines()


@pytest.mark.parametrize("target", ["mkv", "mov"])
def test_remux_preserves_encoded_video_and_all_audio_packets(client, video, tmp_path, target):
    job = submit(client, [("Video.mp4", video.read_bytes())], target)
    assert job["status"] == "done", job
    output = tmp_path / ("result." + target)
    output.write_bytes(result_bytes(client, job))
    assert packet_hashes(output) == packet_hashes(video)
    _, streams = media_probe.inspect(ffmpeg(), output)
    assert sum(kind == "Audio" for kind, _ in streams) == 2


def test_copy_rejects_incompatible_codecs_with_action(client, video):
    job = submit(client, [("Video.mp4", video.read_bytes())], "webm", '{"video_mode":"copy"}')
    assert job["status"] == "failed", job
    assert job["error_code"] == "container_incompatible" and "MKV" in job["error_action"]


@pytest.mark.parametrize("speed", ["fast", "balanced", "quality"])
def test_software_encoding_profiles(video, tmp_path, speed):
    output = tmp_path / (speed + ".mp4")
    media.convert(video, output, "mp4", Options(video_mode="encode", video_speed=speed))
    assert packet_hashes(output) != packet_hashes(video)
    run([ffmpeg(), "-v", "error", "-i", str(output), "-f", "null", "-"])


def test_encoder_listing_is_not_enough_for_hardware_support(monkeypatch):
    calls = []

    def unavailable(arguments, **kwargs):
        calls.append(arguments)
        return subprocess.CompletedProcess(
            arguments,
            0 if "-encoders" in arguments else 1,
            b" V....D h264_nvenc\n V....D h264_qsv\n",
            b"No device",
        )

    media_probe.hardware_h264.cache_clear()
    monkeypatch.setattr(media_probe, "run", unavailable)
    assert media_probe.hardware_h264("test-ffmpeg") is None
    assert len(calls) == 3 and all("-frames:v" in command for command in calls[1:])
    media_probe.hardware_h264.cache_clear()


def test_real_encode_falls_back_to_cpu_after_hardware_failure(video, tmp_path, monkeypatch):
    original = media.run
    attempts = []

    def fail_gpu(arguments, **kwargs):
        if "h264_nvenc" in arguments:
            attempts.append("gpu")
            return subprocess.CompletedProcess(arguments, 1, b"", b"Hardware failed")
        attempts.append("cpu")
        return original(arguments, **kwargs)

    take_warnings()
    monkeypatch.setattr(media, "hardware_h264", lambda executable: "h264_nvenc")
    monkeypatch.setattr(media, "run", fail_gpu)
    output = tmp_path / "fallback.mp4"
    media.convert(video, output, "mp4", Options(video_mode="encode", video_encoder="auto"))
    assert attempts == ["gpu", "cpu"]
    assert any("повторно" in warning for warning in take_warnings())
    run([ffmpeg(), "-v", "error", "-i", str(output), "-f", "null", "-"])


def test_failed_remux_falls_back_and_keeps_warning(client, video, tmp_path):
    subtitle = tmp_path / "captions.srt"
    subtitle.write_text("1\n00:00:00,000 --> 00:00:00,400\nCaption\n", encoding="utf-8")
    source = tmp_path / "with-subtitles.mkv"
    run(
        [
            ffmpeg(),
            "-v",
            "error",
            "-y",
            "-i",
            str(video),
            "-i",
            str(subtitle),
            "-map",
            "0",
            "-map",
            "1",
            "-c",
            "copy",
            str(source),
        ]
    )
    job = submit(client, [("Subtitles.mkv", source.read_bytes())], "mp4")
    assert job["status"] == "done", job
    assert any("Субтитры" in warning for warning in job["warnings"])


@pytest.mark.parametrize("field", ["video_mode", "video_encoder", "ocr_profile"])
def test_invalid_processing_options_rejected(client, png, field):
    response = client.post(
        "/api/jobs",
        files={"files": ("Photo.png", png)},
        data={"target": "pdf", "options": '{"' + field + '":"unknown"}'},
    )
    assert response.status_code == 422
