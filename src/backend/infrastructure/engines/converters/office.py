import sys
import threading
from pathlib import Path

from domain.errors import ConversionError
from domain.models import Options

from infrastructure.engines.capabilities import libreoffice, ms_office
from infrastructure.processes.execution import in_conversion_worker
from infrastructure.processes.runner import run
from infrastructure.processes.timeouts import DOCUMENT_TIMEOUT

# Office COM и отдельные профили LibreOffice не делят состояние между заданиями.
OFFICE_LOCK = threading.Lock()
FILTERS = {
    "document": {
        "pdf": "writer_pdf_Export",
        "docx": "Office Open XML Text",
        "doc": "MS Word 97",
        "odt": "writer8",
        "rtf": "Rich Text Format",
        "txt": "Text (encoded):UTF8",
    },
    "spreadsheet": {
        "pdf": "calc_pdf_Export",
        "xlsx": "Calc MS Excel 2007 XML",
        "xls": "MS Excel 97",
        "ods": "calc8",
        "csv": "Text - txt - csv (StarCalc):44,34,76",
        "tsv": "Text - txt - csv (StarCalc):9,34,76",
    },
    "presentation": {
        "pdf": "impress_pdf_Export",
        "pptx": "Impress MS PowerPoint 2007 XML",
        "ppt": "MS PowerPoint 97",
        "odp": "impress8",
    },
}


def worker_command(family: str, source: Path, output: Path, target: str) -> list[str]:
    # В portable-сборке sys.executable — Forma.exe, а не python.exe.
    prefix = (
        [sys.executable, "--office-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "infrastructure.workers.office"]
    )
    return [*prefix, family, str(source), str(output), target]


def convert(source: Path, output: Path, target: str, options: Options, family: str) -> list[Path]:
    with OFFICE_LOCK:
        executable = libreoffice()
        if executable:
            profile = output.parent / "office-profile"
            run(
                [
                    executable,
                    f"-env:UserInstallation={profile.as_uri()}",
                    "--headless",
                    "--nologo",
                    "--nodefault",
                    "--nofirststartwizard",
                    "--convert-to",
                    f"{target}:{FILTERS[family][target]}",
                    "--outdir",
                    str(output.parent),
                    str(source),
                ],
                timeout=DOCUMENT_TIMEOUT,
            )
            generated = output.parent / f"{source.stem}.{target}"
            if generated.is_file() and generated != output:
                generated.replace(output)
        elif ms_office(family):
            if in_conversion_worker():
                from infrastructure.workers.office import main

                main(family, str(source.resolve()), str(output.resolve()), target)
            else:
                run(worker_command(family, source, output, target), timeout=DOCUMENT_TIMEOUT)
        else:
            raise ConversionError(
                "Для Office-файлов установите LibreOffice или Microsoft Office.", code="office_engine_missing"
            )
    if not output.is_file() or not output.stat().st_size:
        raise ConversionError(
            "Office не создал результат. Проверьте, что файл открывается без пароля.",
            code="office_output_missing",
        )
    return [output]
