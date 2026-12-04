"""Run named test groups sequentially with persistent logs and browser screenshots."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITES = json.loads((ROOT / "config/test-suites.json").read_text("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "group",
        choices=[
            "lint",
            "unit",
            "integration",
            "python",
            "javascript",
            "browser",
            "browser-extended",
            "quick",
            "all",
        ],
    )
    parser.add_argument("--browser", help="Installed Playwright channel, e.g. msedge; default Chromium")
    args = parser.parse_args()
    groups = {
        "quick": ["lint", "unit", "javascript"],
        "all": ["lint", "python", "javascript", "browser", "browser-extended"],
    }.get(args.group, [args.group])
    report = ROOT / "storage/test-results/runs" / (time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}")
    report.mkdir(parents=True)
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    environment["FORMA_TEST_PYTHON"] = sys.executable
    if args.browser:
        environment["FORMA_TEST_BROWSER"] = args.browser
    results = []

    def run(name, command, timeout=600):
        folder = report / name
        folder.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        env = {**environment, "FORMA_TEST_REPORT": str(folder)}
        print(f"Running {name}; log: {folder / 'output.log'}", flush=True)
        with (folder / "output.log").open("w", encoding="utf-8") as log:
            try:
                process = subprocess.Popen(
                    command,
                    cwd=ROOT,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=os.name != "nt",
                )
                try:
                    code = process.wait(timeout=timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt):
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                            stdout=log,
                            stderr=log,
                            check=False,
                        )
                    else:
                        import signal

                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    raise
            except (OSError, subprocess.TimeoutExpired) as error:
                log.write(str(error))
                code = 1
        results.append({"name": name, "code": code, "seconds": round(time.monotonic() - started, 2)})
        (report / "result.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        if code:
            print((folder / "output.log").read_text("utf-8"), flush=True)
            raise SystemExit(f"{name} failed; artifacts: {report}")

    for group in groups:
        if group == "lint":
            run("dependencies", [sys.executable, "tools/build/sync_dependencies.py", "--check"])
            run(
                "lint",
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    "check",
                    "--config",
                    "src/backend/pyproject.toml",
                    "src/backend",
                    "tools",
                    "tests",
                ],
            )
        elif group in {"unit", "integration", "python"}:
            command = [
                sys.executable,
                "-m",
                "pytest",
                "-c",
                "src/backend/pyproject.toml",
                "-q",
                f"--junitxml={report / group / 'junit.xml'}",
            ]
            command += (["tests"] if group == "python" else
                        ["tests/unit"] if group == "unit" else ["tests/integration", "tests/installer"])
            run(group, command)
        elif group == "javascript":
            node = shutil.which("node")
            if not node:
                raise SystemExit("Node.js is required; JavaScript tests were not run")
            run(group, [node, "--test", *map(str, sorted((ROOT / "tests/unit").glob("*.test.mjs")))])
        else:
            node = shutil.which("node")
            if not node:
                raise SystemExit("Node.js is required; browser tests were not run")
            for suite in SUITES[group]:
                run(Path(suite).stem, [node, str(ROOT / suite)], timeout=360)
    print(f"Passed: {len(results)} groups/suites. Artifacts: {report}")


if __name__ == "__main__":
    main()
