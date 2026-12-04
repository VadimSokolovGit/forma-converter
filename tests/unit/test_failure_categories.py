"""Categories depend on declared identity and exception type, never user text."""

import errno

import pytest
from domain.errors import ConversionError
from domain.failure import describe
from domain.failure_categories import CATEGORY_CODES
from infrastructure.installation import COMPONENT_NAMES, component_hint, component_hint_info


@pytest.mark.parametrize("message", ["password OCR слишком большой", "установите движок", "нет листа"])
def test_unknown_legacy_text_stays_raw_with_generic_advice(message):
    failure = describe(ConversionError(message))
    assert failure["message"] == message
    assert failure["code"] == "conversion_failed"
    assert "message_info" not in failure


@pytest.mark.parametrize(
    "identity,category",
    [
        ("pdf_password", "password_protected"),
        ("data_sheet_missing", "sheet_missing"),
        ("media_audio_missing", "no_audio"),
        ("data_encoding_write", "encoding_error"),
        ("worker_input_timeout", "timeout"),
        ("native_source_changed", "source_changed"),
        ("media_copy_incompatible", "container_incompatible"),
        ("image_frames_limit", "limit_exceeded"),
        ("ocr_text_missing", "ocr_failed"),
    ],
)
def test_known_identity_ignores_words_and_locale(identity, category):
    for message in ("English technical detail", "Настройки password OCR", "raw"):
        failure = describe(ConversionError(message, code=identity))
        assert failure["code"] == category
        assert failure["message"] == message
        assert failure["message_info"]["code"] == identity
        assert failure["action_info"]["code"] == "advice_" + category


def test_exception_types_override_untrusted_diagnostic_words():
    for error, category in [
        (PermissionError("password"), "access_denied"),
        (OSError(errno.ENOSPC, "OCR"), "disk_full"),
        (RuntimeError("password"), "invalid_file"),
    ]:
        failure = describe(error)
        assert failure["code"] == category
        assert failure["message_info"]["code"] == "failure_" + category
        assert failure["message"] != str(error)


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_component_action_is_the_platform_hint(platform, monkeypatch):
    monkeypatch.setattr("infrastructure.installation.sys.platform", platform)
    info = component_hint_info("ocr")
    error = ConversionError(component_hint(COMPONENT_NAMES["ocr"]), **info)
    failure = describe(error)
    assert failure["code"] == "engine_missing"
    assert failure["action"] == str(error)
    assert failure["action_info"] == info


def test_category_registry_is_disjoint():
    values = [code for codes in CATEGORY_CODES.values() for code in codes]
    assert len(values) == len(set(values))
