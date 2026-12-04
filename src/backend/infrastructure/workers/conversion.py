"""Один пакет — один изолированный процесс. Поддерживает и старый запрос файла."""

import importlib
import json
import logging
import os
import sys
from pathlib import Path

from domain.execution_plan import ExecutionPlan
from domain.failure import describe
from domain.formats import engine_for
from domain.models import Options

from infrastructure.engines.converters.input_rotation import prepared_source
from infrastructure.files.inspection import source_extension
from infrastructure.processes.execution import progress_snapshot, report, take_warning_records, take_warnings


def main(request_file) -> int:
    from infrastructure.storage.temporary_files import workspace_lease

    with workspace_lease(Path(request_file).parent):
        return _main(request_file)


def _main(request_file: str) -> int:
    request = json.loads(Path(request_file).read_text(encoding="utf-8"))
    os.environ["FORMA_PROGRESS_FILE"] = request["progress"]
    os.environ["FORMA_CONVERSION_WORKER"] = "1"
    result = Path(request["result"])
    try:
        items = request.get("items", [request])
        outputs = []
        groups = []
        warnings = []
        failures = []
        options = Options.model_validate(request["options"])
        # Read old internal worker requests as well as the new separated plan.
        plan = ExecutionPlan.model_validate(
            request.get("plan", {"input_targets": request["options"].get("compression_input_targets", [])})
        )
        if plan.files and len(plan.files) != len(items):
            raise ValueError("Invalid file plan length")
        if plan.input_targets and len(plan.input_targets) != len(items):
            raise ValueError("Invalid execution plan length")
        for index, item in enumerate(items):
            os.environ["FORMA_PROGRESS_INDEX"] = str(index)
            source, output = Path(item["source"]), Path(item["output"])
            engine = (
                "compression"
                if options.operation != "convert"
                else engine_for(source_extension(source), request["target"])
            )
            office = engine in ("document", "spreadsheet", "presentation")
            report(0, "Читаем исходный файл", state="running", code="input_reading")
            take_warnings()
            try:
                module = importlib.import_module(
                    f"infrastructure.engines.converters.{'office' if office else engine}"
                )
                if plan.files:
                    record = plan.files[index]
                    file_options = options.model_copy(
                        update={
                            "rotation": record.rotation,
                            "archive_members": record.archive_members,
                            "database_tables": record.database_tables
                            if record.database_tables is not None else options.database_tables,
                            "input_rotations": [],
                            "archive_selections": [],
                            "file_settings": [],
                        }
                    )
                else:
                    # Legacy internal protocol compatibility.
                    angle = (
                        options.input_rotations[index]
                        if index < len(options.input_rotations)
                        else options.rotation
                    )
                    members = (
                        options.archive_selections[index]
                        if index < len(options.archive_selections)
                        else options.archive_members
                    )
                    file_options = options.model_copy(
                        update={
                            "rotation": angle,
                            "archive_members": members,
                            "input_rotations": [],
                        }
                    )
                if index < len(plan.input_targets):
                    file_options = file_options.model_copy(
                        update={"compression_target_bytes": plan.input_targets[index]}
                    )
                with prepared_source(source, file_options) as (prepared, prepared_options):
                    paths = module.convert(
                        prepared,
                        output,
                        request["target"],
                        prepared_options,
                        **({"family": engine} if office else {}),
                    )
                if not paths or any(not path.is_file() or not path.stat().st_size for path in paths):
                    raise ValueError("Движок создал пустой результат")
            except Exception as exc:
                failure = describe(exc)
                info = failure.get("message_info") or {}
                report(
                    1,
                    failure["message"],
                    state="failed",
                    failure=failure,
                    code=info.get("code"),
                    parameters=info.get("parameters"),
                )
                if options.merge:
                    raise
                logging.exception("Input %s failed", index)
                failures.append({"index": index, **failure})
                output.unlink(missing_ok=True)
                groups.append([])
                continue
            outputs.extend(str(path) for path in paths)
            groups.append([str(path) for path in paths])
            warnings.extend({**record, "index": index} for record in take_warning_records())
            report(
                1,
                "Файл обработан; подготавливаем результат",
                state="converted",
                code="input_converted",
                output_size=sum(path.stat().st_size for path in paths),
            )
        payload = {"outputs": outputs, "groups": groups, "warnings": warnings, "failures": failures}
    except Exception as exc:
        logging.exception("Conversion worker failed")
        payload = {"error": describe(exc)}
    payload["progress"] = progress_snapshot()
    result.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return 1 if "error" in payload else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
