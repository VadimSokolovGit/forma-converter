import io
import json
import os

import pytest
from PIL import Image

from app.compression_budget import allocate
from app.converters import worker
from app.errors import ConversionError
from app.resources import MIB, ResourceBudget
from tests.fixtures.jobs import submit


def test_weighted_allocation_and_both_limits():
    budgets = allocate([200000, 100000, 200], 30000, 16000)
    assert sum(budgets) == 30000
    assert budgets[0] == 16000
    assert budgets[2] == 1024
    assert all(1024 <= budget <= 16000 for budget in budgets)


def test_no_unnecessary_budget_for_small_originals():
    assert allocate([1500, 2000], 100000) == [1500, 2000]
    with pytest.raises(ConversionError):
        allocate([10000, 10000], 1024)


def test_actual_batch_budget_survives_parallel_grouping(client, monkeypatch):
    monkeypatch.setattr(worker, "_budget", ResourceBudget(slots=2, memory=512 * MIB))
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    files = []
    for i in range(6):
        buffer = io.BytesIO()
        width = 100 + i * 30
        Image.frombytes("RGB", (width, 80), os.urandom(width * 80 * 3)).save(
            buffer, "PNG"
        )
        files.append((f"photo{i}.png", buffer.getvalue()))
    sizes = [len(content) for _, content in files]
    expected = dict(zip(sizes, allocate(sizes, 14000, 3000), strict=True))
    seen = []
    original = worker._convert_group

    def capture(items, target, options, progress, plan):
        seen.extend(
            (source.stat().st_size, budget)
            for (source, _), budget in zip(
                items, plan.input_targets, strict=True
            )
        )
        return original(items, target, options, progress, plan)

    monkeypatch.setattr(worker, "_convert_group", capture)
    job = submit(
        client,
        files,
        "zip",
        json.dumps(
            {
                "operation": "compress",
                "photo_metadata": "preserve",
                "compression_target_bytes": 3000,
                "compression_total_bytes": 14000,
                # Old/internal request data must not override scheduler budgets.
                "compression_input_targets": [1024] * 6,
            }
        ),
    )
    assert job["status"] == "done", job
    assert dict(seen) == expected
    assert len(job["outputs"]) == len(files)
    assert job["output_size"] <= 14000
    assert all(file["size"] <= 3000 for file in job["outputs"])


def test_unreachable_total_is_not_silently_ignored(client):
    from pypdf import PdfWriter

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
                "compression_total_bytes": 1024,
            }
        ),
    )
    assert job["status"] == "done", job
    assert job["output_size"] > 1024
    assert any("Суммарный лимит не достигнут" in warning for warning in job["warnings"])
