"""Запуск OCR в отдельном процессе с общим таймаутом конвертера."""

import json
import os
import sys
from pathlib import Path

from domain.errors import ConversionError
from domain.models import Options

from infrastructure.engines.ocr_resources import INSTALL_HINT, INSTALL_HINT_INFO, available
from infrastructure.processes.execution import in_conversion_worker
from infrastructure.processes.runner import run
from infrastructure.processes.timeouts import DOCUMENT_TIMEOUT


def worker_command(source: Path, output: Path, target: str, options: Options) -> list[str]:
    prefix = (
        [sys.executable, "--ocr-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "infrastructure.workers.ocr"]
    )
    command = [
        *prefix,
        str(source.resolve()),
        str(output.resolve()),
        target,
        options.ocr_language,
        options.ocr_mode,
    ]
    if options.ocr_profile != "quality" or options.rotation:
        command.append(options.ocr_profile)
    if options.rotation:
        command.append(str(options.rotation))
    return command


def convert(source: Path, output: Path, target: str, options: Options) -> list[Path]:
    if not available():
        raise ConversionError(
            "OCR недоступен. " + INSTALL_HINT,
            code="ocr_engine_missing",
            parameters={"hint": INSTALL_HINT, "hint_info": INSTALL_HINT_INFO},
        )
    if options.ocr_mode == "off":
        raise ConversionError(
            "Распознавание OCR выключено. Включите его для преобразования фотографии в текст.",
            code="ocr_disabled",
        )
    status = output.with_suffix(output.suffix + ".ocr.json")
    try:
        try:
            if in_conversion_worker():
                from infrastructure.workers.ocr import main

                previous_directory = os.getcwd()
                try:
                    code = main(
                        str(source.resolve()),
                        str(output.resolve()),
                        target,
                        options.ocr_language,
                        options.ocr_mode,
                        options.ocr_profile,
                        *([options.rotation] if options.rotation else []),
                    )
                    if code:
                        raise ConversionError("OCR не смог обработать файл.", code="ocr_file_failed")
                finally:
                    os.chdir(previous_directory)
            else:
                run(worker_command(source, output, target, options), timeout=DOCUMENT_TIMEOUT)
        except ConversionError:
            if status.is_file():
                payload = json.loads(status.read_text(encoding="utf-8"))
                error = payload.get("error")
                if error:
                    info = payload.get("error_info") or {}
                    raise ConversionError(
                        error, code=info.get("code"), parameters=info.get("parameters")
                    ) from None
            raise
        if not output.is_file() or not output.stat().st_size:
            raise ConversionError(
                "OCR не создал результат. Проверьте качество скана.", code="ocr_output_missing"
            )
        return [output]
    finally:
        status.unlink(missing_ok=True)
