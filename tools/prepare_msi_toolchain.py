"""Prepare pinned build-only tools inside the workspace. No global installation."""

import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare(url, digest, archive, destination):
    if not url.startswith("https://") or len(digest) != 128:
        raise RuntimeError("Invalid toolchain manifest")
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.is_file():
        temporary = archive.with_suffix(".download")
        try:
            urllib.request.urlretrieve(url, temporary)
            with temporary.open("rb") as stream:
                if hashlib.file_digest(stream, "sha512").hexdigest() != digest.lower():
                    raise RuntimeError(f"SHA-512 mismatch: {archive.name}")
            temporary.replace(archive)
        finally:
            temporary.unlink(missing_ok=True)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha512").hexdigest() != digest.lower():
            raise RuntimeError(f"SHA-512 mismatch: {archive.name}")
    marker = destination / ".source-sha512"
    if marker.is_file() and marker.read_text("utf-8") == digest:
        return
    destination = destination.resolve()
    if not destination.is_relative_to(ROOT):
        raise RuntimeError("Toolchain destination must remain inside the workspace")
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            if not (destination / entry.filename).resolve().is_relative_to(destination):
                raise RuntimeError("Unsafe archive entry")
        bundle.extractall(destination)
    marker.write_text(digest, encoding="utf-8")


def main():
    config = json.loads((ROOT / "config/msi-toolchain.json").read_text("utf-8"))
    tools = ROOT / "storage/toolchains"
    runtime = config["runtime"]
    prepare(runtime["url"], runtime["hash"], tools / "dotnet-runtime.zip", tools / "dotnet8")
    for package in config["packages"]:
        prepare(
            package["url"],
            package["sha512"],
            tools / f"{package['id']}.{package['version']}.nupkg",
            tools / (package["id"] + "-4"),
        )
    print(f"Verified portable MSI toolchain: WiX {config['wix_version']}")


if __name__ == "__main__":
    main()
