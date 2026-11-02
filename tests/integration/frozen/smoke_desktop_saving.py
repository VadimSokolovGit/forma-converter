"""Проверка автосохранения реального desktop-процесса без вызовов JS-моста."""

import io
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from PIL import Image


def main(runtime_path: Path):
    runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
    settings_path = runtime_path.with_name("desktop-results.json")
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    assert settings["auto_save"], "Включите автосохранение в проверяемом приложении."
    folder = Path(settings["folder"])
    image = io.BytesIO()
    Image.new("RGB", (120, 80), "#6880a8").save(image, "PNG")
    name = f"Проверка сохранения {uuid.uuid4().hex[:6]}.png"
    with httpx.Client(base_url=runtime["url"], timeout=60) as client:
        result = client.post("/api/jobs", files=[("files", (name, image.getvalue()))], data={"target": "pdf"})
        result.raise_for_status()
        identifier = result.json()["id"]
        for _ in range(300):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        assert job["status"] == "done", job
        saved = json.loads(settings_path.read_text(encoding="utf-8"))["jobs"][identifier]
        path = Path(saved["files"]["0000"])
        assert path.parent == folder and path.is_file()
        assert path.read_bytes() == client.get(f"/api/jobs/{identifier}/files/0000").content
        assert not saved["error"]
    report = {
        "frozen": runtime["frozen"],
        "job": identifier,
        "saved": str(path),
        "bytes": path.stat().st_size,
    }
    runtime_path.with_name("saving-smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
