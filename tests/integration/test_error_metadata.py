"""Stable error identity survives transport without breaking legacy clients."""

import json

from forma_desktop.bridge import DesktopApi

from app.errors import ConversionError, PreparationError
from app.failure import describe
from app.models import Job


def test_error_keeps_legacy_args_and_copies_parameters():
    parameters = {"source": ".png", "target": "xlsx"}
    error = PreparationError("legacy detail", 429, code="unsupported_conversion", parameters=parameters)
    parameters["source"] = "changed"
    assert str(error) == "legacy detail"
    assert error.args == ("legacy detail",)
    assert error.status_code == 429
    assert error.error_info["parameters"]["source"] == ".png"
    info = error.error_info
    info["parameters"]["source"] = "changed again"
    assert error.parameters["source"] == ".png"
    assert ConversionError("legacy").error_info is None
    assert ConversionError().args == ()
    assert ConversionError("one", "two").args == ("one", "two")


def test_http_and_native_preserve_identical_preparation_identity(client, png):
    response = client.post("/api/jobs", files={"files": ("Настройки.png", png)},
                           data={"target": "xlsx", "options": json.dumps({})})
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Преобразование .png → xlsx не поддерживается.",
        "error_info": {"code": "unsupported_conversion",
                       "parameters": {"source": ".png", "target": "xlsx"}},
    }
    bridge = DesktopApi(None)

    def reject():
        raise PreparationError(response.json()["detail"], code="unsupported_conversion",
                               parameters={"source": ".png", "target": "xlsx"})

    result = bridge._call(reject)
    assert result == {"ok": False, "error": response.json()["detail"],
                      "error_info": response.json()["error_info"]}


def test_native_legacy_error_shape_is_unchanged():
    def reject():
        raise ConversionError("custom legacy detail")

    assert DesktopApi(None)._call(reject) == {"ok": False, "error": "custom legacy detail"}


def test_failure_identity_does_not_replace_legacy_category():
    error = ConversionError("custom detail", code="unknown_target")
    failure = describe(error)
    assert failure["code"] == "conversion_failed"
    assert failure["message"] == "custom detail"
    assert failure["message_info"] == error.error_info
    assert failure["action_info"]["code"] == "advice_conversion_failed"
    assert "message_info" not in describe(ConversionError("legacy custom detail"))


def test_legacy_history_does_not_guess_message_identity():
    job = Job(id="legacy", names=["Настройки.png"], target="jpg", created_at=1,
              message="custom legacy status", error="custom legacy detail")
    assert job.message_info is None
    assert job.error_info is None
