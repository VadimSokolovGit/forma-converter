"""Headless entry point shared by Python and the frozen desktop executable."""

import json
import sys
from pathlib import Path

from domain.errors import ConversionError
from domain.scan_settings import ScanSettings

from infrastructure.editors.scan_processing import process


def main(folder) -> int:
    from infrastructure.storage.temporary_files import workspace_lease

    with workspace_lease(Path(folder)):
        return _main(folder)


def _main(folder):
    root = Path(folder)
    try:
        settings = ScanSettings.model_validate_json((root / "settings.json").read_text("utf-8"))
        result = process((root / "input.png").read_bytes(), settings)
    except ConversionError as exc:
        result = {"error": str(exc)}
        if exc.error_info is not None:
            result["error_info"] = exc.error_info
    except Exception:
        result = {
            "error": "Не удалось обработать скан. Проверьте изображение.",
            "error_info": {"code": "scan_failed", "parameters": {}},
        }
    (root / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
