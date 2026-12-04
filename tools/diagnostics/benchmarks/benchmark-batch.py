import json
import os
import statistics
import subprocess
import time
from pathlib import Path

root = Path.cwd()
folder = root / "storage/performance-audit/batch-comparison/clean"
folder.mkdir(parents=True, exist_ok=True)
os.environ["FORMA_STORAGE_DIR"] = str(folder / "profile")
exe = root / "release/desktop/Forma/Forma.exe"
source = root / "storage/performance-audit/sample.png"
if not source.is_file():
    raise SystemExit("First run tools/diagnostics/benchmarks/benchmark-conversion.py from the project root.")
items = []
for i in range(8):
    output = folder / str(i)
    output.mkdir(exist_ok=True)
    items.append({"source": str(source), "output": str(output / "out.jpg")})


def invoke(value):
    path = folder / "request.json"
    path.write_text(
        json.dumps(
            {
                **value,
                "target": "jpg",
                "options": {},
                "progress": str(folder / "progress.json"),
                "result": str(folder / "result.json"),
            }
        ),
        encoding="utf-8",
    )
    p = subprocess.run([str(exe), "--conversion-worker", str(path)], timeout=120, capture_output=True)
    assert p.returncode == 0, p.stderr
    assert "outputs" in json.loads((folder / "result.json").read_text(encoding="utf-8"))


results = {"separate_processes": [], "one_batch_process": []}
for trial in range(3):
    start = time.perf_counter()
    for item in items:
        invoke(item)
    results["separate_processes"].append(round(time.perf_counter() - start, 3))
    original = [Path(item["output"]).read_bytes() for item in items]
    start = time.perf_counter()
    invoke({"items": items})
    results["one_batch_process"].append(round(time.perf_counter() - start, 3))
    assert original == [Path(item["output"]).read_bytes() for item in items]
    print("trial", trial, results, flush=True)
results["median_speedup"] = round(
    statistics.median(results["separate_processes"]) / statistics.median(results["one_batch_process"]), 2
)
(folder / "timing.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print(results, flush=True)
