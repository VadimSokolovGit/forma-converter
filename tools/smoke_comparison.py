"""Check comparison/retention endpoints in the actual packaged desktop server."""

import base64
import io
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import psutil
from PIL import Image
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[1]


def main():
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = []
    with TemporaryDirectory(
        prefix="comparison-frozen-", dir=scratch, ignore_cleanup_errors=True
    ) as folder:
        profile = Path(folder)
        (profile / "desktop-results.json").write_text(
            json.dumps(
                {"folder": str(profile / "results"), "auto_save": False, "jobs": {}}
            ),
            encoding="utf-8",
        )
        process = subprocess.Popen(
            [str(ROOT / "release/desktop/Forma/Forma.exe"), "--data-dir", str(profile)],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            deadline = time.monotonic() + 120
            while not (profile / "runtime.json").is_file():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Frozen application did not start")
                time.sleep(0.1)
            runtime = json.loads((profile / "runtime.json").read_text(encoding="utf-8"))
            assert runtime["frozen"]
            with httpx.Client(base_url=runtime["url"], timeout=120) as client:
                for name in (
                    "app",
                    "file-controls",
                    "preset-controls",
                    "history-controls",
                    "previews",
                    "conversion-warnings",
                ):
                    assert (
                        client.get(f"/js/{name}.js").content
                        == (ROOT / f"src/frontend/js/{name}.js").read_bytes()
                    )
                checks.append(
                    "Packaged frontend contains current extracted controllers and comparison UI"
                )
                writer = PdfWriter()
                for index in range(6):
                    writer.add_blank_page(width=300 + index, height=200)
                source = io.BytesIO()
                writer.write(source)
                response = client.post(
                    "/api/jobs",
                    files={"files": ("Six.pdf", source.getvalue())},
                    data={"target": "png"},
                )
                response.raise_for_status()
                identifier = response.json()["id"]
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    job = client.get(f"/api/jobs/{identifier}").json()
                    if job["status"] not in ("queued", "running"):
                        break
                    time.sleep(0.1)
                assert job["status"] == "done" and job["input_retained"], job
                assert (
                    job["outputs"][5]["source_index"] == 0
                    and job["outputs"][5]["source_page"] == 5
                )
                data = client.get(
                    f"/api/jobs/{identifier}/inputs/0/preview?page=5&zoom=3"
                )
                data.raise_for_status()
                data = data.json()
                assert data["pages"][0]["number"] == 6
                with Image.open(
                    io.BytesIO(
                        base64.b64decode(data["pages"][0]["image"].split(",")[1])
                    )
                ) as image:
                    assert image.width == 2400
                checks.append(
                    "Original PDF retained: page 6 rendered at 300 percent (2400 px wide)"
                )
                result = client.get(
                    f"/api/jobs/{identifier}/files/{job['outputs'][5]['id']}/preview?zoom=2"
                )
                result.raise_for_status()
                assert result.json()["kind"] == "image"
                checks.append(
                    "Corresponding result page remains independently previewable"
                )
                assert (
                    client.get(f"/api/jobs/{identifier}/inputs/-1/preview").status_code
                    == 404
                )
                assert client.delete(f"/api/jobs/{identifier}").status_code == 200
                assert (
                    client.get(f"/api/jobs/{identifier}/inputs/0/preview").status_code
                    == 404
                )
                checks.append(
                    "Invalid input index rejected; deleting history removes retained browser copies"
                )
        finally:
            try:
                children = psutil.Process(process.pid).children(recursive=True)
            except psutil.NoSuchProcess:
                children = []
            if process.poll() is None:
                subprocess.run(
                    [
                        str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"),
                        "/PID",
                        str(process.pid),
                        "/T",
                        "/F",
                    ],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                process.wait(timeout=20)
            _, alive = psutil.wait_procs(children, timeout=5)
            for child in alive:
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            psutil.wait_procs(alive, timeout=5)
    report = ROOT / "docs/reports/1.2.7"
    report.mkdir(parents=True, exist_ok=True)
    (report / "comparison.json").write_text(
        json.dumps(checks, indent=2), encoding="utf-8"
    )
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
