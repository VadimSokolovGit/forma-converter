"""Hints carry stable identities while preserving exact legacy installer labels."""

import pytest

from app import installation
from app.installation import component_hint, component_hint_info


@pytest.mark.parametrize("platform,code", [("win32", "hint_component_windows"),
                                          ("darwin", "hint_component_mac")])
def test_component_hint_keeps_platform_and_installer_option(platform, code, monkeypatch):
    monkeypatch.setattr(installation.sys, "platform", platform)
    info = component_hint_info("media")
    assert info["code"] == code
    assert info["parameters"]["name"] == "Аудио и видео — FFmpeg"
    assert info["parameters"]["component_info"]["code"] == "component_media"
    assert info["parameters"]["name"] in component_hint(info["parameters"]["name"])


def test_missing_ocr_admission_carries_nested_hint_and_preserves_detail(client, png, monkeypatch):
    name = "Tesseract · русский и английский"
    hint = component_hint(installation.COMPONENT_NAMES["ocr"])
    monkeypatch.setattr("app.job_preparation.capabilities", lambda: {
        "ocr": {"available": False, "name": name, "hint": hint,
                "name_info": {"code": "engine_ocr_name", "parameters": {}},
                "hint_info": component_hint_info("ocr")}})
    response = client.post("/api/jobs", files={"files": ("Настройки.png", png)}, data={"target": "txt"})
    assert response.status_code == 503
    assert response.json()["detail"] == f"Не установлен движок {name}. {hint}"
    parameters = response.json()["error_info"]["parameters"]
    assert parameters["hint"] == hint
    assert parameters["hint_info"]["parameters"]["component_info"]["code"] == "component_ocr"
    assert parameters["engine_info"]["code"] == "engine_ocr_name"
