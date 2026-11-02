import io
import json

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter

from tests.fixtures.jobs import result_bytes, submit


def document():
    writer = PdfWriter()
    for index in range(4):
        writer.add_blank_page(width=200 + index * 10, height=300)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_edit_reorder_rotate_delete(client):
    original = document()
    job = submit(
        client,
        [("original.pdf", original)],
        "pdf",
        json.dumps(
            {
                "operation": "pdfedit",
                "pdf_pages": [
                    {"index": 3, "rotation": 90},
                    {"index": 0, "rotation": 180},
                ],
            }
        ),
    )
    assert job["status"] == "done", job
    pages = PdfReader(io.BytesIO(result_bytes(client, job))).pages
    assert len(pages) == 2
    assert float(pages[0].mediabox.width) == 230 and pages[0].rotation == 90
    assert float(pages[1].mediabox.width) == 200 and pages[1].rotation == 180
    assert len(PdfReader(io.BytesIO(original)).pages) == 4


def test_edit_split(client):
    job = submit(
        client,
        [("original.pdf", document())],
        "pdf",
        json.dumps(
            {
                "operation": "pdfedit",
                "pdf_pages": [{"index": 2}, {"index": 0}],
                "pdf_split": True,
            }
        ),
    )
    assert job["status"] == "done", job
    assert len(job["outputs"]) == 2
    assert (
        float(PdfReader(io.BytesIO(result_bytes(client, job))).pages[0].mediabox.width)
        == 220
    )


def test_edit_invalid_pages(client):
    job = submit(
        client,
        [("original.pdf", document())],
        "pdf",
        json.dumps({"operation": "pdfedit", "pdf_pages": [{"index": 99}]}),
    )
    assert job["status"] == "failed"
    assert not job["outputs"]


@pytest.mark.parametrize("rotation", [0, 90])
def test_searchable_preserves_artwork(client, rotation):
    image = Image.new("RGB", (1200, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 55)
    draw.text((70, 150), "Hello document 12345", font=font, fill="black")
    draw.text((70, 250), "Привет документ 67890", font=font, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, "PDF", resolution=150)
    original = buffer.getvalue()
    if rotation:
        rotated = PdfWriter()
        rotated.append(PdfReader(io.BytesIO(original)))
        rotated.pages[0].rotate(rotation)
        out = io.BytesIO()
        rotated.write(out)
        original = out.getvalue()
    job = submit(
        client,
        [("scan.pdf", original)],
        "pdf",
        json.dumps({"operation": "pdfedit", "pdf_searchable": True}),
    )
    assert job["status"] == "done", job
    with (
        pymupdf.open(stream=result_bytes(client, job), filetype="pdf") as after,
        pymupdf.open(stream=original, filetype="pdf") as before,
    ):
        text = after[0].get_text()
        assert "12345" in text and "67890" in text, text
        assert "Привет" in text, text
        assert after[0].get_pixmap().samples == before[0].get_pixmap().samples
        assert after[0].search_for("12345")
