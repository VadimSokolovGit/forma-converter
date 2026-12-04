import io
import json
import os
import subprocess

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.dependencies import ffmpeg
from tests.fixtures.jobs import result_bytes, submit


@pytest.mark.parametrize(
    "extension,limit", [("png", 18000), ("jpg", 60000), ("webp", 30000)]
)
def test_images_reach_actual_size_and_keep_format(client, extension, limit):
    buffer = io.BytesIO()
    Image.frombytes("RGB", (640, 480), os.urandom(640 * 480 * 3)).save(
        buffer, "JPEG" if extension == "jpg" else extension.upper()
    )
    original = buffer.getvalue()
    job = submit(
        client,
        [(f"photo.{extension}", original)],
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "compression_target_bytes": limit,
            }
        ),
    )
    assert job["status"] == "done", job
    result = result_bytes(client, job)
    assert len(result) <= limit
    with Image.open(io.BytesIO(result)) as image:
        assert image.format == ("JPEG" if extension == "jpg" else extension.upper())
        assert 0 < image.width <= 640


def test_already_small_keeps_original(client, png):
    job = submit(
        client,
        [("small.png", png)],
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "compression_target_bytes": len(png) + 10000,
                "photo_metadata": "preserve",
            }
        ),
    )
    assert result_bytes(client, job) == png


def test_unreachable_pdf_is_honest_and_preserves_pages(client):
    buffer = io.BytesIO()
    writer = PdfWriter()
    for _ in range(30):
        writer.add_blank_page(width=100, height=100)
    writer.write(buffer)
    job = submit(
        client,
        [("pages.pdf", buffer.getvalue())],
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "compression_target_bytes": 1024,
            }
        ),
    )
    assert job["status"] == "done", job
    assert len(PdfReader(io.BytesIO(result_bytes(client, job))).pages) == 30
    assert any("не достигнут" in warning for warning in job["warnings"])


def test_real_video_target(client, tmp_path):
    executable = ffmpeg()
    if not executable:
        pytest.skip("FFmpeg not installed")
    video = tmp_path / "video.mp4"
    subprocess.run(
        [
            executable,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=12",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=500",
            "-t",
            "3",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-c:a",
            "aac",
            str(video),
        ],
        check=True,
    )
    job = submit(
        client,
        [("video.mp4", video.read_bytes())],
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "compression_target_bytes": 40000,
            }
        ),
    )
    assert job["status"] == "done", job
    result = result_bytes(client, job)
    assert len(result) <= 40000, job
    assert b"ftyp" in result[:30]
