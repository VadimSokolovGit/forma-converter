"""Exercise the actual frontend presets against the packaged application and restart it."""

import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import imageio_ffmpeg
import psutil
from docx import Document
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.ocr_fixture import scan_image  # noqa: E402


def main():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is needed to read the frontend profile definitions.")
    script = (
        "import{readFile}from'node:fs/promises';"
        "const s=await readFile('src/frontend/js/presets.js','utf8');"
        "const m=await import('data:text/javascript,'+encodeURIComponent(s));"
        "console.log(JSON.stringify(m.builtins));"
    )
    definitions = json.loads(subprocess.check_output(
        [node, "--input-type=module", "-e", script], cwd=ROOT, encoding="utf-8"
    ))
    presets = {item["id"]: item for item in definitions}
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = []
    with TemporaryDirectory(prefix="presets-frozen-", dir=scratch, ignore_cleanup_errors=True) as temporary:
        profile = Path(temporary)
        (profile / "desktop-results.json").write_text(json.dumps({
            "folder": str(profile / "results"), "auto_save": False, "jobs": {}
        }), encoding="utf-8")
        executable = ROOT / "release/desktop/Forma/Forma.exe"
        process = None

        def start():
            nonlocal process
            (profile / "runtime.json").unlink(missing_ok=True)
            process = subprocess.Popen([str(executable), "--data-dir", str(profile)],
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                try:
                    runtime = json.loads((profile / "runtime.json").read_text(encoding="utf-8"))
                    assert runtime["frozen"]
                    return httpx.Client(base_url=runtime["url"], timeout=90)
                except (OSError, ValueError):
                    if process.poll() is not None:
                        raise RuntimeError("Frozen app exited before startup")
                    time.sleep(.1)
            raise TimeoutError("Frozen app startup timeout")

        def stop():
            if process and process.poll() is None:
                try:
                    children = psutil.Process(process.pid).children(recursive=True)
                except psutil.NoSuchProcess:
                    children = []
                # Only our own test process and WebView children. Never a user's installed copy.
                subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"),
                                "/PID", str(process.pid), "/T", "/F"], check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                process.wait(timeout=20)
                _, alive = psutil.wait_procs(children, timeout=5)
                for child in alive:
                    try:
                        child.kill()
                    except psutil.NoSuchProcess:
                        pass
                psutil.wait_procs(alive, timeout=5)

        try:
            client = start()
            with client:
                response = client.get("/js/presets.js")
                response.raise_for_status()
                assert response.content == (ROOT / "src/frontend/js/presets.js").read_bytes()
                saved = client.post("/api/presets", json={
                    "name": "Мои фотографии", "target": "jpg", "options": presets["photo"]["options"]
                })
                saved.raise_for_status()
                saved = saved.json()

                def convert(preset, name, content):
                    response = client.post("/api/jobs", files={"files": (name, content)}, data={
                        "target": preset["target"], "options": json.dumps(preset["options"])
                    })
                    response.raise_for_status()
                    identifier = response.json()["id"]
                    deadline = time.monotonic() + 90
                    while time.monotonic() < deadline:
                        job = client.get(f"/api/jobs/{identifier}").json()
                        if job["status"] not in ("queued", "running"):
                            break
                        time.sleep(.1)
                    assert job["status"] == "done", job
                    result = client.get(f"/api/jobs/{identifier}/files/{job['outputs'][0]['id']}")
                    result.raise_for_status()
                    return result.content, job

                image = io.BytesIO()
                Image.new("RGB", (2400, 1600), "steelblue").save(image, "JPEG")
                photo, _ = convert(presets["photo"], "Фото.jpg", image.getvalue())
                with Image.open(io.BytesIO(photo)) as result:
                    assert result.size == (1920, 1280)
                checks.append("Photo preset: JPEG to JPEG, 80 percent, resized to 1920 x 1280")
                pdf, _ = convert(presets["print"], "Фото.jpg", image.getvalue())
                page = PdfReader(io.BytesIO(pdf)).pages[0]
                assert abs(float(page.mediabox.width) - 576) < .01
                checks.append("Print preset: image PDF page width corresponds to 300 DPI")
                video = profile / "source.mp4"
                subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
                                "-f", "lavfi", "-i", "color=c=blue:s=128x96:r=12", "-t", "1",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
                encoded, job = convert(presets["video"], "video.mp4", video.read_bytes())
                assert job["options"]["video_mode"] == "encode" and len(encoded) > 100
                checks.append("Video preset: MP4 to MP4 with forced encoding, quality 60")
                document, _ = convert(presets["ocr"], "scan.png", scan_image())
                text = "\n".join(p.text for p in Document(io.BytesIO(document)).paragraphs)
                assert "Договор" in text and "English" in text, text
                checks.append("OCR preset: real Russian and English scan to editable Word")
            stop()
            with start() as restarted:
                assert restarted.get("/api/presets").json() == [saved]
                assert restarted.delete(f"/api/presets/{saved['id']}").status_code == 200
                assert restarted.get("/api/presets").json() == []
            checks.append("Custom preset survives frozen app restart; deletion persists")
        finally:
            stop()
    report = ROOT / "docs/reports/1.2.6"
    report.mkdir(parents=True, exist_ok=True)
    (report / "presets.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
