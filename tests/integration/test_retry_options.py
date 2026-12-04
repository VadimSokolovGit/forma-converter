"""Retry must preserve file identity when a partial batch is narrowed down."""

import io
import json
import shutil
import zipfile

import pytest
from forma_desktop.inputs import InputService
from PIL import Image

from app.converters import worker
from app.models import Options
from app.option_selection import select_options
from tests.fixtures.jobs import result_bytes, submit, wait_job


@pytest.mark.parametrize("local", [False, True], ids=["web", "desktop"])
def test_partial_retry_rotates_second_and_third_files(client, tmp_path, png, monkeypatch, local):
    original = worker.convert_many
    captured = []

    def fail_two_once(items, target, options, progress):
        captured.append(options.model_copy(deep=True))
        if len(captured) > 1:
            return original(items, target, options, progress)
        source, output = items[0]
        shutil.copyfile(source, output)
        return worker.BatchResult([output], [
            dict(index=index, message="Temporary failure", action="Retry", code="test")
            for index in (2, 1)  # Completion order is not input order.
        ])

    monkeypatch.setattr(worker, "convert_many", fail_two_once)
    options = dict(input_rotations=[0, 180, 90], quality=77)
    names = ["first.png", "second.png", "third.png"]
    if local:
        service = InputService(client.app.state.store)
        paths = [tmp_path / name for name in names]
        for path in paths:
            path.write_bytes(png)
        registered = service.register([str(path) for path in paths])
        assert not registered["errors"]
        job = service.convert([item["nativeId"] for item in registered["files"]], "jpg", options)
        job = wait_job(client, job["id"])
    else:
        job = submit(client, [(name, png) for name in names], "jpg", json.dumps(options))
    assert job["status"] == "partial", job
    response = client.post(f"/api/jobs/{job['id']}/retry")
    assert response.status_code == 202, response.text
    retried = wait_job(client, response.json()["id"])
    assert retried["status"] == "done", retried
    assert retried["names"] == names[1:]
    assert [item["id"] for item in retried["inputs"]] == [item["id"] for item in job["inputs"][1:]]
    assert retried["options"]["input_rotations"] == [180, 90]
    assert captured[1].quality == 77
    assert captured[0].input_rotations == [0, 180, 90]
    for index, expected in enumerate([(96, 64), (64, 96)]):
        with Image.open(io.BytesIO(result_bytes(client, retried, index))) as image:
            assert image.size == expected
    if local:
        assert all(path.read_bytes() == png for path in paths)


def test_subset_keeps_archive_choices_and_recalculates_compression_plan():
    options = Options(
        archive_selections=[["first.txt"], ["second.txt"], ["third.txt"]],
        input_rotations=[0, 90, 270],
        compression_total_bytes=10000,
        compression_target_bytes=6000,
        compression_input_targets=[3000, 3000, 4000],
    )
    selected = select_options(options, [1, 2])
    assert selected.archive_selections == [["second.txt"], ["third.txt"]]
    assert selected.input_rotations == [90, 270]
    assert "compression_input_targets" not in selected.model_dump()
    assert selected.compression_total_bytes == 10000
    assert selected.compression_target_bytes == 6000
    selected.archive_selections[0].append("changed.txt")
    assert options.archive_selections[1] == ["second.txt"]


def test_subset_uses_global_fallbacks_for_older_saved_options():
    options = Options(rotation=270, archive_members=["shared.txt"])
    selected = select_options(options, [1, 2])
    assert selected.input_rotations == [270, 270]
    assert selected.archive_selections == [["shared.txt"], ["shared.txt"]]


def test_partial_retry_extracts_selected_members_of_correct_archives(client, monkeypatch):
    original = worker.convert_many
    calls = []

    def fail_two_once(items, target, options, progress):
        calls.append(1)
        if len(calls) > 1:
            return original(items, target, options, progress)
        output = items[0][1]
        output.write_text("first result", encoding="utf-8")
        return worker.BatchResult([output], [
            dict(index=index, message="Temporary failure", action="Retry", code="test")
            for index in (1, 2)
        ])

    monkeypatch.setattr(worker, "convert_many", fail_two_once)
    archives = []
    for index in range(3):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr(f"chosen-{index}.txt", f"selected-{index}")
            archive.writestr("skip.txt", "must not be extracted")
        archives.append((f"archive-{index}.zip", content.getvalue()))
    options = dict(operation="extract", archive_selections=[[f"chosen-{i}.txt"] for i in range(3)])
    job = submit(client, archives, "zip", json.dumps(options))
    assert job["status"] == "partial", job
    response = client.post(f"/api/jobs/{job['id']}/retry")
    assert response.status_code == 202, response.text
    retried = wait_job(client, response.json()["id"])
    assert retried["status"] == "done", retried
    assert len(retried["outputs"]) == 2
    assert [item["id"] for item in retried["inputs"]] == [item["id"] for item in job["inputs"][1:]]
    assert [result_bytes(client, retried, i) for i in range(2)] == [b"selected-1", b"selected-2"]
