"""Real route and native failures retain their safe text, status and message identity."""

import base64
import json

from forma_desktop.bridge import DesktopApi
from pydantic import ValidationError

from app.scan_editor import ScanSettings, from_data_url


def test_invalid_scan_survives_worker_http_and_native(client):
    response = client.post("/api/editor/scan", files={"file": ("Настройки.png", b"invalid image")})
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Не удалось обработать скан. Проверьте изображение.",
        "error_info": {"code": "scan_failed", "parameters": {}},
    }
    data = "data:image/png;base64," + base64.b64encode(b"invalid image").decode()
    native = DesktopApi(None)._call(from_data_url, data, {})
    assert native == {
        "ok": False,
        "error": response.json()["detail"],
        "error_info": response.json()["error_info"],
    }


def test_editor_validation_and_request_rejections_have_safe_codes(client, png):
    response = client.post("/api/editor/source", files={"file": ("Настройки.pdf", png)})
    assert response.status_code == 400
    assert response.json()["error_info"]["code"] == "image_editor_types"
    response = client.post(
        "/api/editor/scan",
        files={"file": ("Настройки.png", png)},
        data={"settings": json.dumps({"mode": "private-invalid-value"})},
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Проверьте параметры обработки скана.",
        "error_info": {"code": "scan_settings_invalid", "parameters": {}},
    }
    assert "private-invalid-value" not in response.text
    missing = client.get("/api/jobs/" + "0" * 32)
    assert missing.status_code == 404
    assert missing.json()["error_info"]["code"] == "job_not_found"
    response = client.post("/api/jobs", files={"files": ("Настройки.png", b"")}, data={"target": "jpg"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Файл «Настройки.png» пуст."
    assert response.json()["error_info"] == {
        "code": "filename_empty",
        "parameters": {"name": "Настройки.png"},
    }


def test_native_validation_and_oserror_keep_safe_generic_text():
    def invalid():
        ScanSettings(mode="private-invalid-value")

    def denied():
        raise PermissionError("private path")

    for operation in (invalid, denied):
        result = DesktopApi(None)._call(operation)
        assert result == {
            "ok": False,
            "error": "Проверьте файл и выбранные параметры.",
            "error_info": {"code": "native_check_parameters", "parameters": {}},
        }
    # The service still uses the standard validation exception type internally.
    try:
        invalid()
    except ValidationError:
        pass
    else:
        raise AssertionError("Expected ValidationError")
