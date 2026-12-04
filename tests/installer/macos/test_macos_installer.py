"""Disposable macOS runner only: verify CPU selection and install the universal PKG."""

import argparse
import json
import os
import platform
import plistlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true" or not os.environ.get("RUNNER_TEMP"):
        raise SystemExit("Installation test is restricted to disposable GitHub Actions runners.")
    application = Path("/Applications/Forma.app")
    if application.exists():
        raise SystemExit("Forma already exists; preserving it and refusing installation test.")
    architecture = platform.machine()
    choices = subprocess.check_output(
        ["installer", "-showChoiceChangesXML", "-pkg", str(args.package.resolve()), "-target", "/"]
    )
    selected = {
        item["choiceIdentifier"]: bool(item["attributeSetting"])
        for item in plistlib.loads(choices)
        if item["choiceAttribute"] == "selected" and item["choiceIdentifier"] in ("arm64", "x86_64")
    }
    assert selected == {"arm64": architecture == "arm64", "x86_64": architecture == "x86_64"}, selected
    subprocess.run(["sudo", "installer", "-pkg", str(args.package.resolve()), "-target", "/"], check=True)
    executable = application / "Contents/MacOS/Forma"
    actual = subprocess.check_output(["lipo", "-archs", str(executable)], text=True).strip()
    assert actual == architecture, (architecture, actual)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(application)], check=True)
    subprocess.run(
        [str(ROOT / ".venv/bin/python"), str(ROOT / "tests/integration/frozen/test_macos.py"),
         "--app", str(application)],
        check=True,
    )
    report = {
        "passed": True,
        "architecture": architecture,
        "automatic_selection": selected,
        "installed_to": str(application),
        "native_conversions_and_window": True,
    }
    (ROOT / "storage/macos-tests/installer.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
