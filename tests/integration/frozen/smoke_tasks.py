"""Проверяет новые задания и предпросмотр через API запущенного desktop EXE."""

import io
import json
import sys
import time
from pathlib import Path

import httpx
from PIL import Image


def run(runtime_path: Path, scan_path: Path):
    runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
    assert runtime["frozen"]
    passed = []
    with httpx.Client(base_url=runtime["url"], timeout=60) as client:
        def wait(identifier, statuses, timeout=60):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{identifier}").json()
                if job["status"] in statuses:
                    return job
                time.sleep(0.1)
            raise AssertionError(job)

        scan = scan_path.read_bytes()
        result = client.post("/api/preview", files={"file": (scan_path.name, scan)})
        result.raise_for_status()
        assert result.json()["page_count"] == 20 and len(result.json()["pages"]) == 4
        passed.append("PDF preview: first four pages of twenty")

        response = client.post("/api/jobs", files={"files": (scan_path.name, scan)}, data={"target": "docx"})
        response.raise_for_status()
        identifier = response.json()["id"]
        job = wait(identifier, {"running"})
        # Дожидаемся запуска worker, чтобы проверить отмену реального OCR.
        deadline = time.monotonic() + 30
        while "OCR" not in job["message"] and time.monotonic() < deadline:
            time.sleep(0.15)
            job = client.get(f"/api/jobs/{identifier}").json()
        assert "OCR" in job["message"], job
        client.post(f"/api/jobs/{identifier}/cancel").raise_for_status()
        job = wait(identifier, {"cancelled"}, timeout=10)
        assert job["retry_available"] and not job["outputs"]
        passed.append("running OCR cancellation with retry retained")

        response = client.post(f"/api/jobs/{identifier}/retry")
        response.raise_for_status()
        retry = response.json()
        assert retry["id"] != identifier and retry["retry_of"] == identifier
        client.post(f"/api/jobs/{retry['id']}/cancel").raise_for_status()
        assert wait(retry["id"], {"cancelled"})["retry_available"]
        passed.append("retry creates a separate cancellable task")

        content = io.BytesIO()
        Image.new("RGB", (100, 80), "#9681d8").save(content, "PNG")
        raw = content.getvalue()
        response = client.post("/api/jobs", files={"files": ("Фото.png", raw)}, data={"target": "pdf"})
        response.raise_for_status()
        job = wait(response.json()["id"], {"done", "failed"})
        assert job["status"] == "done", job
        assert job["input_size"] == len(raw) and job["output_size"] > 0
        preview = client.get(f"/api/jobs/{job['id']}/files/{job['outputs'][0]['id']}/preview")
        preview.raise_for_status()
        assert preview.json()["page_count"] == 1
        passed.append("result preview and before/after sizes")

        response = client.post(
            "/api/jobs", files={"files": ("Сломан.png", b"invalid")}, data={"target": "jpg"}
        )
        response.raise_for_status()
        job = wait(response.json()["id"], {"done", "failed"})
        assert job["status"] == "failed" and job["error_action"] and job["retry_available"]
        passed.append("conversion failure explains a recovery action")
    return {"passed": passed}


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False, indent=2))
