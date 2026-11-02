"""Real data/image converters retain specific error identity through failed jobs."""

import io
import json

from openpyxl import Workbook
from PIL import Image

from tests.fixtures.jobs import result_bytes, submit


def test_missing_worksheet_keeps_user_name_as_parameter(client):
    buffer = io.BytesIO()
    workbook = Workbook()
    workbook.active.title = "Данные"
    workbook.active.append(["a", "b"])
    workbook.save(buffer)
    workbook.close()
    job = submit(
        client, [("Настройки.xlsx", buffer.getvalue())], "csv", json.dumps({"sheet_name": "Настройки"})
    )
    assert job["status"] == "failed"
    assert job["error_info"] == {"code": "data_sheet_missing", "parameters": {"sheet": "Настройки"}}
    assert job["error_code"] == "sheet_missing"
    assert "«Настройки»" in job["error"]
    assert job["failures"][0]["message_info"] == job["error_info"]


def test_damaged_icc_keeps_specific_failure_and_can_be_removed(client):
    buffer = io.BytesIO()
    Image.new("RGB", (32, 16), "red").save(buffer, "PNG", icc_profile=b"invalid ICC profile")
    content = buffer.getvalue()
    failed = submit(client, [("Настройки.png", content)], "jpg")
    assert failed["status"] == "failed"
    assert failed["error_info"] == {"code": "photo_icc_invalid", "parameters": {}}
    recovered = submit(client, [("Настройки.png", content)], "jpg", json.dumps({"color_profile": "remove"}))
    assert recovered["status"] == "done", recovered
    with Image.open(io.BytesIO(result_bytes(client, recovered))) as image:
        assert image.size == (32, 16)


def test_svg_external_resource_rejection_has_same_code_in_preview_and_conversion(client):
    content = b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><image href="https://example.invalid/private.png"/></svg>'
    preview = client.post("/api/preview", files={"file": ("Настройки.svg", content)})
    assert preview.status_code == 400
    assert preview.json()["error_info"] == {"code": "svg_external_image", "parameters": {}}
    failed = submit(client, [("Настройки.svg", content)], "png")
    assert failed["status"] == "failed"
    assert failed["error_info"] == preview.json()["error_info"]
    assert failed["error"] == preview.json()["detail"]
