"""No GUI: verify packaged code/assets and exercise the actual frozen batch worker."""

import hashlib
import json
import os
import sys
import types
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from PyInstaller.archive.readers import CArchiveReader
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))

from app.converters import worker  # noqa: E402
from app.models import Options  # noqa: E402
from app.version import __version__  # noqa: E402


def code_signature(code):
    return (
        code.co_code,
        tuple(code_signature(c) if isinstance(c, types.CodeType) else c for c in code.co_consts),
        code.co_names,
        code.co_varnames,
        code.co_argcount,
        code.co_posonlyargcount,
        code.co_kwonlyargcount,
        code.co_flags,
        code.co_freevars,
        code.co_cellvars,
        code.co_exceptiontable,
    )


def main():
    distribution = ROOT / "release/desktop/Forma"
    executable = distribution / "Forma.exe"
    archive = CArchiveReader(str(executable)).open_embedded_archive("PYZ.pyz")
    modules = [
        "app.jobs",
        "app.job_history",
        "app.job_execution",
        "app.job_downloads",
        "app.main",
        "app.preview",
        "app.models",
        "app.dependencies",
        "app.ocr_resources",
        "app.installation",
        "app.converters.markup",
        "app.input_progress",
        "app.media_progress",
        "app.execution",
        "app.timeouts",
        "app.conversion_worker",
        "app.converters.worker",
        "app.converters.media",
        "app.converters.process",
        "app.converters.office",
        "app.converters.ocr",
        "app.converters.pdf_word",
        "app.converters.ebooks",
        "forma_desktop.inputs",
        "forma_desktop.results",
        "app.job_preparation",
        "app.settings",
        "app.input_files",
        "app.execution_plan",
        "app.job_scheduler",
        "app.job_status",
        "app.temporary_files",
        "app.filenames",
        "app.notices",
        "app.failure_categories",
        "app.version",
    ]
    modules += [f"app.api.{path.stem}" for path in sorted((ROOT / "src/backend/app/api").glob("*.py"))
                if path.stem != "__init__"]
    modules += [f"domain.{path.stem}" for path in sorted((ROOT / "src/backend/domain").glob("*.py"))
                if path.stem != "__init__"]
    aliases = json.loads((ROOT / "config/backend-module-aliases.json").read_text("utf-8"))
    modules += list(aliases) + list(aliases.values())
    for package in ("infrastructure", "services"):
        modules += [".".join(path.relative_to(ROOT / "src/backend").with_suffix("").parts)
                    for path in sorted((ROOT / "src/backend" / package).rglob("*.py"))
                    if path.stem != "__init__"]
    modules = list(dict.fromkeys(modules))
    assert (distribution / "_internal/infrastructure/VERSION").read_text("utf-8").strip() == __version__
    for module in modules:
        source = ROOT / "src/backend" / (module.replace(".", "/") + ".py")
        compiled = compile(source.read_text(encoding="utf-8"), str(source), "exec")
        assert code_signature(archive.extract(module)) == code_signature(compiled), module
    for source in (ROOT / "src/frontend").rglob("*"):
        if source.is_file():
            packaged = distribution / "_internal/frontend" / source.relative_to(ROOT / "src/frontend")
            assert packaged.read_bytes() == source.read_bytes(), source
    checks = [
        f"{len(modules)} packaged modules match final source code",
        "All packaged frontend bytes match source",
    ]
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="frozen-", dir=scratch) as temporary:
        root = Path(temporary)
        os.environ["FORMA_STORAGE_DIR"] = str(root / "profile")
        sys.frozen, sys.executable = True, str(executable)
        good, bad = root / "good.png", root / "bad.png"
        Image.new("RGB", (96, 64), (80, 120, 160)).save(good)
        bad.write_bytes(b"invalid")
        items = []
        for index, source in enumerate((good, bad, good)):
            output = root / str(index) / "output.jpg"
            output.parent.mkdir()
            items.append((source, output))
        events = []
        results = worker.convert_many(items, "jpg", Options(), events.append)
        assert len(results) == 2 and [item["index"] for item in results.failures] == [1]
        assert {item["index"] for item in events if item.get("state") in ("converted", "failed")} == {0, 1, 2}
        for path in results:
            with Image.open(path) as image:
                assert image.size == (96, 64)
        checks.append("Actual frozen batch: two valid JPEGs survive one corrupt input with indexed error")
        pdf = root / "six.pdf"
        writer = PdfWriter()
        for index in range(6):
            writer.add_blank_page(width=300 + index, height=200)
        with pdf.open("wb") as stream:
            writer.write(stream)
        folder = root / "pdf-results"
        folder.mkdir()
        pages = worker.convert(pdf, folder / "page.png", "png", Options(), lambda value: None)
        assert len(pages) == 6 and all(path.stat().st_size for path in pages)
        checks.append("Actual frozen PDF worker: six-page PDF to six PNGs")
    report = {
        "passed": True,
        "checks": checks,
        "exe_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "clean_windows_installer": "not run by this check: see installer-lifecycle CI or Sandbox report",
    }
    destination = ROOT / "docs/reports" / __version__ / "frozen-check.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
