import io
import json

from PIL import Image

from app.converters import worker
from app.models import Job
from app.resources import MIB, ResourceBudget
from tests.fixtures.jobs import result_bytes, submit


def test_reordered_and_removed_files_keep_settings_in_parallel(client, png, monkeypatch):
    monkeypatch.setattr(worker, "_budget", ResourceBudget(slots=2, memory=512 * MIB))
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    observed = []
    original = worker._convert_group

    def capture(items, target, options, progress, plan):
        observed.extend((file.id, file.rotation) for file in plan.files)
        return original(items, target, options, progress, plan)

    monkeypatch.setattr(worker, "_convert_group", capture)
    # File B was deleted and C moved before A; old positional fields are stale.
    options = dict(file_settings=[dict(id="file-c", rotation=270), dict(id="file-a", rotation=0)],
                   input_rotations=[0, 90])
    job = submit(client, [("C.png", png), ("A.png", png)], "jpg", json.dumps(options))
    assert job["status"] == "done", job
    assert [item["id"] for item in job["inputs"]] == ["file-c", "file-a"]
    assert sorted(observed) == [("file-a", 0), ("file-c", 270)]
    assert [output["source_id"] for output in job["outputs"]] == ["file-c", "file-a"]
    for index, expected in enumerate([(64, 96), (96, 64)]):
        with Image.open(io.BytesIO(result_bytes(client, job, index))) as image:
            assert image.size == expected


def test_old_history_migrates_to_stable_ids_and_keeps_file_options():
    raw = dict(id="old-job", target="png", names=["A.jpg", "B.jpg"], created_at=1,
               options=dict(input_rotations=[90, 180], archive_selections=[None, ["B.txt"]]))
    job = Job.model_validate(raw)
    again = Job.model_validate(raw)
    assert [file.id for file in job.inputs] == [file.id for file in again.inputs]
    assert job.inputs[1].rotation == 180
    assert job.inputs[1].archive_members == ["B.txt"]
    restored = Job.model_validate_json(job.model_dump_json())
    assert restored.inputs == job.inputs


def test_duplicate_or_incomplete_file_identity_rejected_before_reservation(client, png):
    for settings in [
        [dict(id="same"), dict(id="same")],
        [dict(id="only-one")],
    ]:
        response = client.post("/api/jobs", files=[("files", ("A.png", png)), ("files", ("B.png", png))],
                               data={"target": "jpg", "options": json.dumps(dict(file_settings=settings))})
        assert response.status_code == 400, response.text
        assert not list(client.app.state.store.root.iterdir())
