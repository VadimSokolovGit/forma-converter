"""Запуск OCR в отдельном процессе с общим таймаутом конвертера."""

import json
import os
import sys
from pathlib import Path

from app.converters.process import run
from app.errors import ConversionError
from app.execution import in_conversion_worker
from app.models import Options
from app.ocr_resources import INSTALL_HINT, available
from app.timeouts import DOCUMENT_TIMEOUT


def worker_command(source: Path, output: Path, target: str, options: Options) -> list[str]:
    prefix = (
        [sys.executable, "--ocr-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "app.ocr_worker"]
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
        raise ConversionError("OCR недоступен. " + INSTALL_HINT)
    if options.ocr_mode == "off":
        raise ConversionError(
            "Распознавание OCR выключено. Включите его для преобразования фотографии в текст."
        )
    status = output.with_suffix(output.suffix + ".ocr.json")
    try:
        try:
            if in_conversion_worker():
                from app.ocr_worker import main

                previous_directory = os.getcwd()
                try:
                    code = main(
                        str(source.resolve()), str(output.resolve()), target,
                        options.ocr_language, options.ocr_mode,
                        options.ocr_profile,
                        *([options.rotation] if options.rotation else []),
                    )
                    if code:
                        raise ConversionError("OCR не смог обработать файл.")
                finally:
                    os.chdir(previous_directory)
            else:
                run(worker_command(source, output, target, options), timeout=DOCUMENT_TIMEOUT)
        except ConversionError:
            if status.is_file():
                error = json.loads(status.read_text(encoding="utf-8")).get("error")
                if error:
                    raise ConversionError(error) from None
            raise
        if not output.is_file() or not output.stat().st_size:
            raise ConversionError("OCR не создал результат. Проверьте качество скана.")
        return [output]
    finally:
        status.unlink(missing_ok=True)
