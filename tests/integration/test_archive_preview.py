import gzip
import io
import json
import tarfile
import zipfile

import py7zr
import pytest

from tests.fixtures.jobs import result_bytes, submit


def contents(extension, tmp_path):
    members = {"docs/a.txt": b"alpha", "docs/b.txt": b"beta", "other.txt": b"other"}
    buffer = io.BytesIO()
    if extension == "zip":
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("docs/", b"")
            for name, data in members.items():
                archive.writestr(name, data)
    elif extension == "7z":
        path = tmp_path / "archive.7z"
        with py7zr.SevenZipFile(path, "w") as archive:
            for index, (name, data) in enumerate(members.items()):
                source = tmp_path / f"file{index}"
                source.write_bytes(data)
                archive.write(source, name)
        return path.read_bytes()
    else:
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for name, data in members.items():
                item = tarfile.TarInfo(name)
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
    return buffer.getvalue()


@pytest.mark.parametrize("extension", ["zip", "7z", "tgz"])
def test_catalog_and_selected_extraction(client, extension, tmp_path):
    data = contents(extension, tmp_path)
    listing = client.post(
        "/api/archive/contents", files={"file": (f"archive.{extension}", data)}
    )
    assert listing.status_code == 200, listing.text
    assert {
        entry["path"] for entry in listing.json()["entries"] if not entry["directory"]
    } == {
        "docs/a.txt",
        "docs/b.txt",
        "other.txt",
    }
    job = submit(
        client,
        [(f"archive.{extension}", data)],
        "zip",
        json.dumps(
            {
                "operation": "extract",
                "archive_selections": [["docs/b.txt"]],
            }
        ),
    )
    assert job["status"] == "done", job
    assert len(job["outputs"]) == 1
    assert result_bytes(client, job) == b"beta"


def test_folder_and_independent_archive_choices(client, tmp_path, monkeypatch):
    from app.converters import worker
    from app.resources import MIB, ResourceBudget

    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    monkeypatch.setattr(worker, "_budget", ResourceBudget(slots=2, memory=512 * MIB))
    data = contents("zip", tmp_path)
    job = submit(
        client,
        [("one.zip", data), ("two.zip", data)],
        "zip",
        json.dumps(
            {
                "operation": "extract",
                "archive_selections": [["docs"], ["other.txt"]],
            }
        ),
    )
    assert job["status"] == "done", job
    assert len(job["outputs"]) == 3
    assert {result_bytes(client, job, i) for i in range(3)} == {
        b"alpha",
        b"beta",
        b"other",
    }


def test_unsafe_members_rejected_before_extraction(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../outside.txt", b"bad")
        archive.writestr("good.txt", b"ok")
    listing = client.post(
        "/api/archive/contents", files={"file": ("unsafe.zip", buffer.getvalue())}
    )
    assert listing.status_code == 400
    job = submit(
        client,
        [("unsafe.zip", buffer.getvalue())],
        "zip",
        json.dumps(
            {
                "operation": "extract",
                "archive_selections": [["good.txt"]],
            }
        ),
    )
    assert job["status"] == "failed"
    assert not job["outputs"]


def test_plain_gzip_single_member(client):
    content = gzip.compress(b"plain data")
    response = client.post(
        "/api/archive/contents", files={"file": ("plain.gz", content)}
    )
    assert response.status_code == 200, response.text
    assert response.json()["entries"] == [
        {"path": "plain", "directory": False, "size": 10}
    ]
    job = submit(
        client,
        [("plain.gz", content)],
        "zip",
        json.dumps(
            {
                "operation": "extract",
                "archive_selections": [["plain"]],
            }
        ),
    )
    assert result_bytes(client, job) == b"plain data"


@pytest.mark.parametrize("selection", [[], ["missing.txt"]])
def test_empty_or_unknown_selection_does_not_extract_everything(
    client, tmp_path, selection
):
    job = submit(
        client,
        [("archive.zip", contents("zip", tmp_path))],
        "zip",
        json.dumps(
            {
                "operation": "extract",
                "archive_selections": [selection],
            }
        ),
    )
    assert job["status"] == "failed"
    assert not job["outputs"]
