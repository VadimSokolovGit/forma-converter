"""Prepare verified native Mac engines without modifying /Applications."""

import hashlib
import json
import plistlib
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def download(asset, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        with destination.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == asset["sha256"]:
                return
    temporary = destination.with_suffix(destination.suffix + ".download")
    urllib.request.urlretrieve(asset["url"], temporary)
    with temporary.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != asset["sha256"]:
            temporary.unlink()
            raise RuntimeError(f"Checksum mismatch: {destination.name}")
    temporary.replace(destination)


def main():
    if sys.platform != "darwin":
        raise SystemExit("Run this preparation on macOS.")
    manifest = json.loads((ROOT / "config/macos-engines.json").read_text("utf-8"))
    image = ROOT / "storage/downloads/calibre-macos.dmg"
    download(manifest["calibre"], image)
    destination = ROOT / "storage/engines/macos/calibre.app"
    with tempfile.TemporaryDirectory(prefix="forma-calibre-") as mount:
        subprocess.run(
            ["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, str(image)], check=True
        )
        try:
            source = Path(mount) / "calibre.app"
            info = plistlib.loads((source / "Contents/Info.plist").read_bytes())
            if info["CFBundleShortVersionString"] != manifest["calibre"]["version"]:
                raise RuntimeError("Calibre version mismatch")
            # ditto preserves framework symlinks and executable permissions.
            destination.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ditto", str(source), str(destination)], check=True)
        finally:
            subprocess.run(["hdiutil", "detach", mount], check=True)
    for asset in manifest["sources"]:
        download(asset, ROOT / "src/backend/resources/sources" / asset["name"])
    print(f"Verified native Calibre: {destination}")


if __name__ == "__main__":
    main()
