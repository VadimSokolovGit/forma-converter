from app import ocr_resources
from app.errors import ConversionError
from app.failure import describe
from app.installation import component_hint
from tools.installer_layout import COMPONENTS, component_for, generate


def test_distribution_partition_is_complete_and_disjoint(tmp_path):
    samples = {
        "Forma.exe": "core",
        "_internal/python312.dll": "core",
        "_internal/pypandoc/files/pandoc.exe": "markup",
        "_internal/resources/sources/pandoc-3.9.tar.gz": "markup",
        "_internal/imageio_ffmpeg/binaries/ffmpeg.exe": "media",
        "_internal/resources/calibre/app/python314.dll": "books",
        "_internal/resources/sources/calibre-9.17.0.tar.xz": "books",
        "_internal/resources/tessdata/rus.traineddata": "ocr",
        "_internal/tesserocr/tesserocr.cp312-win_amd64.pyd": "ocr",
        "_internal/tesserocr.libs/leptonica.dll": "ocr",
    }
    for relative, component in samples.items():
        assert component_for(relative.replace("/", "\\")) == component
        source = tmp_path / "bundle" / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(b"example")
    generated = tmp_path / "output/files.iss"
    generate(tmp_path / "bundle", generated)
    records = generated.read_text("utf-8-sig").splitlines()[1:]
    assert len(records) == len(samples)
    assert sum("solidbreak" in line for line in records) == len(COMPONENTS)
    assert all(sum(f"Components: {group};" in line for group in COMPONENTS) == 1 for line in records)
    assert all(line.count('Source: "') == 1 and 'DestDir: "{app}' in line for line in records)


def test_component_advice_points_to_single_installer():
    for component in (
        "OCR",
        "Аудио и видео — FFmpeg",
        "Документы и разметка — Pandoc",
        "Электронные книги — Calibre",
    ):
        failure = describe(ConversionError(component_hint(component)))
        assert failure["code"] == "engine_missing"
        assert "экране компонентов" in failure["action"]
        assert "из папки" not in failure["action"]


def test_ocr_models_without_native_engine_are_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr_resources, "tessdata_dir", lambda: tmp_path)
    for name in ("rus", "eng", "osd"):
        (tmp_path / f"{name}.traineddata").touch()

    def missing(_):
        raise ImportError("Optional native engine was not selected")

    monkeypatch.setattr(ocr_resources.importlib, "import_module", missing)
    assert not ocr_resources.available()
