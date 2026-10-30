"""Web and native adapters must enforce the same conversion admission policy."""

import json

import pytest
from forma_desktop.inputs import InputService

from app.errors import ConversionError
from app.filenames import safe_name


@pytest.mark.parametrize("target,options,status", [
    ("../pdf", {}, 400),
    ("mp3", {"merge": True}, 400),
    ("xlsx", {}, 400),
    ("zip", {"operation": "extract"}, 429),
])
def test_web_and_native_reject_same_request(client, tmp_path, png, target, options, status):
    path = tmp_path / "photo.png"
    path.write_bytes(png)
    service = InputService(client.app.state.store)
    native_id = service.register([str(path)])["files"][0]["nativeId"]
    response = client.post("/api/jobs", files={"files": (path.name, png)},
                           data={"target": target, "options": json.dumps(options)})
    assert response.status_code == status, response.text
    with pytest.raises(ConversionError) as error:
        service.convert([native_id], target, options)
    assert str(error.value) == response.json()["detail"]
    assert not list(client.app.state.store.root.iterdir())


def test_missing_engine_has_same_message_and_no_job(client, tmp_path, png, monkeypatch):
    monkeypatch.setattr("app.job_preparation.capabilities", lambda: {
        "images": dict(available=False, name="Pillow", hint="Install Pillow.")
    })
    path = tmp_path / "photo.png"
    path.write_bytes(png)
    service = InputService(client.app.state.store)
    native_id = service.register([str(path)])["files"][0]["nativeId"]
    response = client.post("/api/jobs", files={"files": (path.name, png)}, data={"target": "jpg"})
    assert response.status_code == 503, response.text
    with pytest.raises(ConversionError) as error:
        service.convert([native_id], "jpg", {})
    assert str(error.value) == response.json()["detail"]
    assert not list(client.app.state.store.root.iterdir())


def test_filename_rules_are_transport_independent(client, tmp_path):
    assert safe_name(r"C:\folder\CON.PNG") == "_CON.png"
    assert safe_name("../../photo.png") == "photo.png"
    with pytest.raises(ConversionError):
        safe_name("...")
    # Native archive packing can accept arbitrary names without importing HTTP.
    path = tmp_path / "unknown.custom"
    path.write_bytes(b"content")
    service = InputService(client.app.state.store)
    result = service.register([str(path)], allow_unknown=True)
    assert not result["errors"]
    assert result["files"][0]["name"] == path.name
    response = client.post("/api/inspect", files={"file": ("...", b"content")})
    assert response.status_code == 400
