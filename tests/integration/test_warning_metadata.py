"""Warnings keep old strings and retain identities through worker/history boundaries."""

import io
import json

from PIL import Image

from app.execution import take_warning_records, take_warnings, warn
from app.jobs import JobStore
from app.notices import pack_warnings, warning_record
from tests.fixtures.jobs import submit


def test_legacy_warning_consumer_still_receives_strings_and_drains_records():
    take_warnings()
    warn("legacy")
    warn("coded", code="warning_image_target")
    assert take_warnings() == ["legacy", "coded"]
    assert take_warning_records() == []
    parameters = {"actual": 123, "limit": 100}
    warn("over limit", code="warning_target_unmet", parameters=parameters)
    parameters["actual"] = 999
    assert take_warning_records() == [{"message": "over limit", "message_info": {
        "code": "warning_target_unmet", "parameters": {"actual": 123, "limit": 100}}}]
    assert take_warnings() == []


def test_deduplication_keeps_order_and_every_input_index():
    records = [warning_record("same", code="warning_first_frame", index=1),
               warning_record("legacy", index=0),
               warning_record("same", code="warning_first_frame", index=2)]
    messages, details = pack_warnings(records)
    assert messages == ["same", "legacy"]
    assert [item["warning_index"] for item in details] == [0, 1, 0]
    assert [item["index"] for item in details] == [1, 0, 2]
    assert details[1]["message_info"] is None


def test_real_worker_warnings_keep_both_sources_and_reload_history(client):
    image = io.BytesIO()
    Image.new("RGB", (96, 64), "red").save(image, "JPEG", quality=95)
    job = submit(client, [("Настройки.jpg", image.getvalue()), ("Настройки.jpg", image.getvalue())],
                 "zip", json.dumps({"operation": "compress"}))
    assert job["status"] == "done", job
    details = [item for item in job["warning_details"]
               if item["message_info"]["code"] == "warning_image_compression"]
    assert {item["index"] for item in details} == {0, 1}
    assert len({item["warning_index"] for item in details}) == 1
    assert len(job["warnings"]) == len(set(job["warnings"]))
    for entry in job["warning_details"]:
        assert job["warnings"][entry["warning_index"]] == entry["message"]
    recovered = JobStore(client.app.state.store.root)
    try:
        assert recovered.get(job["id"]).warning_details == job["warning_details"]
    finally:
        recovered.close()
    client.app.state.store.history.update(job["id"], warnings=["legacy replacement"])
    assert client.app.state.store.get(job["id"]).warning_details == []
