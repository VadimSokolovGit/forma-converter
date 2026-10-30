"""Shared request validation for HTTP uploads and native file grants.

Adapters retain transport limits and file-access rules. This module has no HTTP
or desktop dependencies and allocates no jobs or temporary files.
"""

import re
from pathlib import Path

from app.config import MAX_FILES
from app.dependencies import capabilities
from app.errors import ConversionError, PreparationError
from app.formats import engine_for
from app.input_files import bind_files
from app.models import Options


def validate_formats(names: list[str], target: str, options: Options, *, check_engines=True) -> None:
    """Validate operations, optionally checking currently installed engines."""
    available = capabilities() if check_engines else None
    for name in names:
        extension = Path(name).suffix[1:].lower()
        if options.operation != "convert":
            from app.converters.compression import validate

            try:
                validate(extension, target, options)
            except ConversionError as exc:
                # Preserve the existing upload API's rejection code.
                raise PreparationError(str(exc), 429, code=exc.code, parameters=exc.parameters) from exc
            continue
        engine = engine_for(extension, target)
        if not engine:
            raise PreparationError(
                f"Преобразование {Path(name).suffix} → {target} не поддерживается.",
                code="unsupported_conversion",
                parameters={"source": Path(name).suffix, "target": target},
            )
        if available is not None and not available[engine]["available"]:
            raise PreparationError(
                f"Не установлен движок {available[engine]['name']}. "
                + available[engine].get("hint", "Установите зависимости."),
                503,
                code="preparation_engine_missing",
                parameters={
                    "engine": available[engine]["name"],
                    "engine_info": available[engine].get("name_info"),
                    "hint": available[engine].get("hint", "Установите зависимости."),
                    "hint_info": available[engine].get("hint_info")
                    if "hint" in available[engine]
                    else {"code": "hint_dependencies", "parameters": {}},
                },
            )


def prepare_job(names: list[str], target: str, settings: Options | dict) -> Options:
    """Return validated settings before either adapter reserves a job."""
    options = Options.model_validate(settings)
    if not 1 <= len(names) <= MAX_FILES:
        raise PreparationError(
            "Можно загрузить от 1 до 20 файлов.", code="file_count", parameters={"maximum": MAX_FILES}
        )
    if not isinstance(target, str) or not re.fullmatch(r"[a-z0-9]{2,5}", target):
        raise PreparationError("Неизвестный выходной формат.", code="unknown_target")
    options.grouped().validate_operation(target, len(names))
    try:
        bind_files(names, options, "validation")
    except ValueError as exc:
        raise PreparationError(
            "Индивидуальные настройки не соответствуют списку файлов.", code="file_settings_mismatch"
        ) from exc
    validate_formats(names, target, options)
    return options
