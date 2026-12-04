"""Адаптер pdf2docx: движок работает в отдельном процессе, в том числе в EXE."""

import sys
from pathlib import Path

from domain.errors import ConversionError

from infrastructure.processes.execution import in_conversion_worker
from infrastructure.processes.runner import run
from infrastructure.processes.timeouts import DOCUMENT_TIMEOUT


def worker_command(source: Path, output: Path) -> list[str]:
    prefix = (
        [sys.executable, "--pdf-word-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "infrastructure.workers.pdf_word"]
    )
    return [*prefix, str(source.resolve()), str(output.resolve())]


def convert(source: Path, output: Path) -> list[Path]:
    # PyMuPDF не поддерживает одновременные вызовы из потоков очереди.
    # Отдельный процесс также ограничивает время работы и изолирует сбои движка.
    if in_conversion_worker():
        from infrastructure.workers.pdf_word import main

        main(str(source.resolve()), str(output.resolve()))
    else:
        run(worker_command(source, output), timeout=DOCUMENT_TIMEOUT)
    if not output.is_file() or not output.stat().st_size:
        raise ConversionError(
            "Движок PDF → Word не создал документ. Проверьте исходный PDF.", code="pdf_word_output_missing"
        )
    return [output]
