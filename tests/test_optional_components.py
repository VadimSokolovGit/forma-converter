from app import dependencies, ocr_resources
from app.errors import ConversionError
from app.failure import describe


def test_missing_component_has_installation_advice():
    error = describe(
        ConversionError(
            "OCR недоступен. " + ocr_resources.INSTALL_HINT,
            code="ocr_engine_missing",
            parameters={
                "hint": ocr_resources.INSTALL_HINT,
                "hint_info": ocr_resources.INSTALL_HINT_INFO,
            },
        )
    )
    assert error["code"] == "engine_missing"
    assert "Установите компонент" in error["action"]


def test_external_ocr_models_discovered_in_frozen_base(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    monkeypatch.delenv("FORMA_TESSDATA_DIR", raising=False)
    monkeypatch.setattr(ocr_resources.sys, "frozen", True, raising=False)
    monkeypatch.setattr(ocr_resources.sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    models = tmp_path / "user/Forma/components/ocr/tessdata"
    assert ocr_resources.tessdata_dir() == models
    assert not ocr_resources.available()
    models.mkdir(parents=True)
    for lang in ("rus", "eng", "osd"):
        (models / f"{lang}.traineddata").touch()
    assert ocr_resources.available()
    (models / "eng.traineddata").unlink()
    assert not ocr_resources.available()


def test_books_component_discovery(tmp_path, monkeypatch):
    from app import config

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("CALIBRE_PATH", raising=False)
    monkeypatch.setattr(dependencies.shutil, "which", lambda _: None)
    from dataclasses import replace

    monkeypatch.setattr(config, "PATHS", replace(config.PATHS, root=tmp_path, backend=tmp_path))
    executable = tmp_path / "Forma/components/books/calibre/ebook-convert.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    dependencies.calibre.cache_clear()
    try:
        assert dependencies.calibre() == str(executable)
    finally:
        dependencies.calibre.cache_clear()
