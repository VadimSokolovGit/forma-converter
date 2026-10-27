import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "storage/performance-audit"
WORK.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "src/backend"))
os.environ["FORMA_STORAGE_DIR"] = str(WORK / "profile")
from PIL import Image  # noqa: E402

from app import preview  # noqa: E402
from app.converters.images import convert  # noqa: E402
from app.models import Options  # noqa: E402

source = WORK / "sample.png"
Image.effect_noise((2400, 1600), 70).convert("RGB").save(source)
results = {"input_bytes": source.stat().st_size, "dimensions": [2400, 1600]}


def bench(name, fn, n=3):
    values = []
    for i in range(n):
        start = time.perf_counter()
        fn(i)
        values.append(round(time.perf_counter() - start, 4))
    results[name] = values
    print(name, values, flush=True)


bench("direct_png_jpg", lambda i: convert(source, WORK / "direct.jpg", "jpg", Options()))
bench("preview_png", lambda i: preview.from_path(source))
exe = ROOT / "release/desktop/Forma/Forma.exe"


def worker(i):
    folder = WORK / f"worker-{i}"
    folder.mkdir(exist_ok=True)
    req = {
        "source": str(source),
        "output": str(folder / "out.jpg"),
        "target": "jpg",
        "options": Options().model_dump(),
        "progress": str(folder / "progress.json"),
        "result": str(folder / "result.json"),
    }
    p = folder / "request.json"
    p.write_text(json.dumps(req), encoding="utf-8")
    run = subprocess.run([str(exe), "--conversion-worker", str(p)], timeout=90, capture_output=True)
    assert run.returncode == 0, (run.returncode, run.stderr)
    assert "outputs" in json.loads((folder / "result.json").read_text(encoding="utf-8"))


bench("frozen_worker_png_jpg", worker)
# 50 MiB of already compressed JPEG content, to measure redundant ZIP deflate.
payload = WORK / "compressed-payload.bin"
block = (WORK / "direct.jpg").read_bytes()
with payload.open("wb") as f:
    for _ in range((50 * 1024 * 1024) // len(block) + 1):
        f.write(block)
results["zip_input_bytes"] = payload.stat().st_size


def zip_test(kind):
    with zipfile.ZipFile(WORK / "payload.zip", "w", compression=kind) as z:
        z.write(payload, payload.name)


bench("zip_deflated_50MiB", lambda i: zip_test(zipfile.ZIP_DEFLATED), 2)
bench("zip_stored_50MiB", lambda i: zip_test(zipfile.ZIP_STORED), 2)
(WORK / "measurements.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
