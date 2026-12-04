import io
import json

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.converters import worker
from app.models import Options
from app.resources import MIB, ResourceBudget
from tests.fixtures.jobs import result_bytes, submit


def test_individual_turns_follow_batch_indices_across_parallel_lanes(
    client, monkeypatch
):
    monkeypatch.setattr(worker, "_budget", ResourceBudget(slots=2, memory=512 * MIB))
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    image = Image.new("RGB", (80, 40), "blue")
    image.paste("red", (0, 0, 40, 20))
    content = io.BytesIO()
    image.save(content, "PNG")
    angles = [90, 0, 270, 180]
    job = submit(
        client,
        [(f"{i}.png", content.getvalue()) for i in range(4)],
        "png",
        json.dumps({"input_rotations": angles}),
    )
    assert job["status"] == "done", job
    for i, angle in enumerate(angles):
        with Image.open(io.BytesIO(result_bytes(client, job, i))) as actual:
            expected = image.rotate(-angle, expand=True)
            assert actual.size == expected.size
            assert actual.tobytes() == expected.tobytes()
    assert job["options"]["input_rotations"] == angles


def test_pdf_turn_preserves_vector_pages_and_original(client):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=100)
    writer.add_blank_page(width=200, height=400).rotate(90)
    source = io.BytesIO()
    writer.write(source)
    raw = source.getvalue()
    job = submit(
        client, [("pages.pdf", raw)], "pdf", json.dumps({"input_rotations": [90]})
    )
    assert job["status"] == "done", job
    pdf = PdfReader(io.BytesIO(result_bytes(client, job)))
    assert [page.rotation for page in pdf.pages] == [90, 180]
    assert tuple(pdf.pages[0].mediabox) == (0, 0, 300, 100)
    assert [page.rotation for page in PdfReader(io.BytesIO(raw)).pages] == [0, 90]


def test_pdf_render_applies_turn(client):
    writer = PdfWriter()
    writer.add_blank_page(width=144, height=72)
    source = io.BytesIO()
    writer.write(source)
    job = submit(
        client,
        [("page.pdf", source.getvalue())],
        "png",
        json.dumps({"input_rotations": [90], "dpi": 72}),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as image:
        assert image.size == (72, 144)


@pytest.mark.parametrize("angles", [[45], [90] * 21])
def test_invalid_input_turns_rejected(angles):
    with pytest.raises(ValueError):
        Options(input_rotations=angles)
