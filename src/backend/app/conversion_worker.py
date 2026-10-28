"""Один пакет — один изолированный процесс. Поддерживает и старый запрос файла."""

import importlib
import json
import logging
import os
import sys
from pathlib import Path

from app.converters.input_rotation import prepared_source
from app.execution import progress_snapshot, report, take_warnings
from app.failure import describe
from app.formats import engine_for
from app.inspection import source_extension
from app.models import Options


def main(request_file: str) -> int:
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
        for index, item in enumerate(items):
            os.environ["FORMA_PROGRESS_INDEX"] = str(index)
            source, output = Path(item["source"]), Path(item["output"])
            engine = (
                "compression"
                if options.operation != "convert"
                else engine_for(source_extension(source), request["target"])
            )
            office = engine in ("document", "spreadsheet", "presentation")
            report(0, "Читаем исходный файл", state="running")
            take_warnings()
            try:
                module = importlib.import_module(f"app.converters.{'office' if office else engine}")
                angle = (
                    options.input_rotations[index]
                    if index < len(options.input_rotations)
                    else options.rotation
                )
                file_options = options.model_copy(update={"rotation": angle, "input_rotations": []})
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
                report(1, failure["message"], state="failed", failure=failure)
                if options.merge:
                    raise
                logging.exception("Input %s failed", index)
                failures.append({"index": index, **failure})
                output.unlink(missing_ok=True)
                groups.append([])
                continue
            outputs.extend(str(path) for path in paths)
            groups.append([str(path) for path in paths])
            warnings.extend({"index": index, "message": message} for message in take_warnings())
            report(
                1,
                "Файл обработан; подготавливаем результат",
                state="converted",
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
