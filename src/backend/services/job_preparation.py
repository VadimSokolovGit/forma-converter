"""Shared request validation for HTTP uploads and native file grants.

Adapters retain transport limits and file-access rules. This module has no HTTP
or desktop dependencies and allocates no jobs or temporary files.
"""

import re
from pathlib import Path

from domain.errors import ConversionError, RuleError
from domain.formats import engine_for
from domain.input_files import bind_files
from domain.models import Options
from domain.operation_rules import validate

from services.errors import PreparationError, RejectionReason
from services.ports import CapabilityProvider


class PreparationService:
    def __init__(self, capabilities: CapabilityProvider, *, max_files: int):
        self.capabilities = capabilities
        self.max_files = max_files

    def validate_formats(
        self,
        names: list[str],
        target: str,
        options: Options,
        *,
        check_engines=True,
        capability_provider: CapabilityProvider | None = None,
    ) -> None:
        """Validate operations, optionally checking currently installed engines."""
        provider = capability_provider if capability_provider is not None else self.capabilities
        available = provider() if check_engines else None
        for name in names:
            extension = Path(name).suffix[1:].lower()
            if options.operation != "convert":
                try:
                    validate(extension, target, options)
                except ConversionError as exc:
                    # Preserve the existing upload API's rejection code.
                    raise PreparationError(
                        str(exc),
                        reason=RejectionReason.RESOURCE_LIMIT,
                        code=exc.code,
                        parameters=exc.parameters,
                    ) from exc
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
                    reason=RejectionReason.ENGINE_MISSING,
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

    def prepare_job(self, names: list[str], target: str, settings: Options | dict) -> Options:
        """Return validated settings before either adapter reserves a job."""
        options = Options.model_validate(settings)
        if not 1 <= len(names) <= self.max_files:
            raise PreparationError(
                "Можно загрузить от 1 до 20 файлов.",
                code="file_count",
                parameters={"maximum": self.max_files},
            )
        if not isinstance(target, str) or not (target == "sqlite" or re.fullmatch(r"[a-z0-9]{2,5}", target)):
            raise PreparationError("Неизвестный выходной формат.", code="unknown_target")
        try:
            options.grouped().validate_operation(target, len(names))
        except RuleError as error:
            reason = (
                RejectionReason.RESOURCE_LIMIT
                if error.code == "compression_total_minimum"
                else RejectionReason.INVALID
            )
            raise PreparationError(
                str(error), reason=reason, code=error.code, parameters=error.parameters
            ) from error
        try:
            bind_files(names, options, "validation")
        except ValueError as exc:
            raise PreparationError(
                "Индивидуальные настройки не соответствуют списку файлов.", code="file_settings_mismatch"
            ) from exc
        self.validate_formats(names, target, options)
        return options
