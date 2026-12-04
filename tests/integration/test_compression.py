import io
import json
import zipfile

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from tests.fixtures.jobs import result_bytes, submit


@pytest.mark.parametrize("target", ["zip", "7z", "tgz", "xz"])
def test_archive_roundtrip(client, target):
    content = b"hello compression\n" * 300
    job = submit(
        client, [("hello.txt", content)], target, json.dumps({"operation": "pack"})
    )
    assert job["status"] == "done", job
    packed = result_bytes(client, job)
    assert len(packed) < len(content)
    extracted = submit(
        client,
        [(job["outputs"][0]["name"], packed)],
        "zip",
        json.dumps({"operation": "extract"}),
    )
    assert extracted["status"] == "done", extracted
    assert result_bytes(client, extracted) == content


def test_image_compression_keeps_format_and_pixels(client, png):
    job = submit(
        client, [("photo.png", png)], "zip", json.dumps({"operation": "compress"})
    )
    assert job["status"] == "done", job
    assert job["outputs"][0]["name"].endswith(".png")
    output = result_bytes(client, job)
    assert len(output) <= len(png)
    assert (
        Image.open(io.BytesIO(output)).tobytes()
        == Image.open(io.BytesIO(png)).tobytes()
    )


def test_pdf_compression(client):
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(buffer)
    job = submit(
        client,
        [("page.pdf", buffer.getvalue())],
        "zip",
        json.dumps({"operation": "compress"}),
    )
    assert job["status"] == "done", job
    assert result_bytes(client, job).startswith(b"%PDF")


def test_extract_rejects_traversal(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.txt", "bad")
    job = submit(
        client,
        [("bad.zip", buffer.getvalue())],
        "zip",
        json.dumps({"operation": "extract"}),
    )
    assert job["status"] == "failed"
    assert not job["outputs"]


def test_rotation_is_not_undone_by_original_size_fallback(client):
    source = io.BytesIO()
    Image.new("RGB", (80, 40), "blue").save(source, "PNG", optimize=True)
    job = submit(
        client,
        [("photo.png", source.getvalue())],
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "photo_metadata": "preserve",
                "input_rotations": [90],
            }
        ),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as image:
        assert image.size == (40, 80)


def test_pdf_compression_preserves_selected_rotation(client):
    source = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=100)
    writer.write(source)
    job = submit(
        client,
        [("page.pdf", source.getvalue())],
        "zip",
        json.dumps({"operation": "compress", "input_rotations": [90]}),
    )
    assert job["status"] == "done", job
    assert PdfReader(io.BytesIO(result_bytes(client, job))).pages[0].rotation == 90
