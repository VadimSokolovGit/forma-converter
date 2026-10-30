"""Process and optional-engine failures have stable identities without exposing stderr."""

import subprocess
import sys

import pytest

from app.converters import ebooks, markup, media, office
from app.converters.process import run
from app.errors import ConversionError
from app.installation import COMPONENT_NAMES, component_hint, component_hint_info
from app.models import Options


@pytest.mark.parametrize(
    "module,dependency,component",
    [
        (media, "ffmpeg", "media"),
        (ebooks, "calibre", "ebooks"),
        (markup, "pandoc", "markup"),
    ],
)
def test_missing_components_reuse_platform_hint_identity(
    tmp_path, monkeypatch, module, dependency, component
):
    monkeypatch.setattr(module, dependency, lambda: None)
    with pytest.raises(ConversionError) as error:
        module.convert(tmp_path / "source", tmp_path / "result", "pdf", Options())
    assert str(error.value) == component_hint(COMPONENT_NAMES[component])
    assert error.value.error_info == component_hint_info(component)


@pytest.mark.parametrize(
    "detail,code",
    [
        ("private diagnostic", "engine_process_failed"),
        ("Invalid data found", "media_read_failed"),
        ("Stream map '0:a' matches no streams", "media_audio_missing"),
    ],
)
def test_real_process_exit_maps_diagnostics_to_safe_error(detail, code):
    with pytest.raises(ConversionError) as error:
        run([sys.executable, "-c", "import sys;sys.stderr.write(sys.argv[1]);sys.exit(1)", detail])
    assert error.value.error_info == {"code": code, "parameters": {}}
    assert detail not in str(error.value)


def test_process_start_and_timeout_preserve_specific_identity(tmp_path):
    with pytest.raises(ConversionError) as error:
        run([str(tmp_path / "missing-program.exe")])
    assert error.value.code == "engine_start_failed"
    with pytest.raises(ConversionError) as error:
        run([sys.executable, "-c", "import time;time.sleep(10)"], timeout=0)
    assert error.value.error_info == {"code": "engine_process_timeout", "parameters": {"minutes": "0"}}


def test_office_and_book_rejections_preserve_messages(tmp_path, monkeypatch):
    monkeypatch.setattr(office, "libreoffice", lambda: None)
    monkeypatch.setattr(office, "ms_office", lambda family: False)
    with pytest.raises(ConversionError) as error:
        office.convert(tmp_path / "source.docx", tmp_path / "result.pdf", "pdf", Options(), "document")
    assert error.value.code == "office_engine_missing"
    monkeypatch.setattr(ebooks, "calibre", lambda: "calibre")
    monkeypatch.setattr(
        ebooks, "run", lambda *args, **kwargs: subprocess.CompletedProcess([], 1, b"DRM protected", b"")
    )
    with pytest.raises(ConversionError) as error:
        ebooks.convert(tmp_path / "source.epub", tmp_path / "result.mobi", "mobi", Options())
    assert error.value.code == "ebook_drm"
