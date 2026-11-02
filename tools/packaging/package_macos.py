"""Build an architecture-specific component or one automatic universal Installer PKG."""

import argparse
import json
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.build.project_metadata import application_version  # noqa: E402


def version():
    return application_version()


def component(app, architecture, destination):
    build = ROOT / "storage/build/macos"
    build.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pkg-", dir=build) as temporary:
        folder = Path(temporary)
        stage = folder / "root"
        (stage / "Applications").mkdir(parents=True)
        subprocess.run(["ditto", str(app), str(stage / "Applications/Forma.app")], check=True)
        properties = folder / "components.plist"
        properties.write_bytes(
            plistlib.dumps(
                [
                    {
                        "RootRelativeBundlePath": "Applications/Forma.app",
                        "BundleIsRelocatable": False,
                        "BundleIsVersionChecked": True,
                        "BundleHasStrictIdentifier": True,
                        "BundleOverwriteAction": "upgrade",
                    }
                ]
            )
        )
        output = destination / f"Forma-{version()}-{architecture}.pkg"
        subprocess.run(
            [
                "pkgbuild",
                "--root",
                str(stage),
                "--component-plist",
                str(properties),
                "--install-location",
                "/",
                "--ownership",
                "recommended",
                "--identifier",
                f"local.forma.converter.{architecture}",
                "--version",
                version(),
                str(output),
            ],
            check=True,
        )
        return output


def universal(components, destination):
    destination.mkdir(parents=True, exist_ok=True)
    root = ET.Element("installer-gui-script", minSpecVersion="2")
    ET.SubElement(root, "title").text = "Forma"
    ET.SubElement(
        root, "options", customize="never", hostArchitectures="arm64,x86_64", **{"require-scripts": "true"}
    )
    ET.SubElement(
        root, "domains", enable_anywhere="false", enable_currentUserHome="false", enable_localSystem="true"
    )
    check = ET.SubElement(root, "volume-check")
    versions = ET.SubElement(check, "allowed-os-versions")
    ET.SubElement(versions, "os-version", min="15.0")
    ET.SubElement(
        root, "script"
    ).text = "function isAppleSilicon() { return system.sysctl('hw.optional.arm64') == 1; }"
    outline = ET.SubElement(root, "choices-outline")
    line = ET.SubElement(outline, "line", choice="forma")
    ET.SubElement(root, "choice", id="forma", title="Forma", visible="false")
    for architecture in ("arm64", "x86_64"):
        package = components / f"Forma-{version()}-{architecture}.pkg"
        if not package.is_file():
            raise RuntimeError(f"Missing native component: {package.name}")
        ET.SubElement(line, "line", choice=architecture)
        choice = ET.SubElement(
            root,
            "choice",
            id=architecture,
            title="Forma",
            visible="false",
            selected="isAppleSilicon()" if architecture == "arm64" else "!isAppleSilicon()",
        )
        identifier = f"local.forma.converter.{architecture}"
        ET.SubElement(choice, "pkg-ref", id=identifier)
        reference = ET.SubElement(root, "pkg-ref", id=identifier, version=version(), onConclusion="none")
        reference.text = package.name
        close = ET.SubElement(reference, "must-close")
        ET.SubElement(close, "app", id="local.forma.converter")
    resources = ROOT / "deploy/macos/installer"
    ET.SubElement(root, "welcome", file="welcome.html", **{"mime-type": "text/html"})
    ET.SubElement(root, "conclusion", file="conclusion.html", **{"mime-type": "text/html"})
    distribution = destination / "Distribution.xml"
    ET.indent(root)
    ET.ElementTree(root).write(distribution, encoding="utf-8", xml_declaration=True)
    output = destination / f"Forma-Setup-{version()}-macOS.pkg"
    subprocess.run(
        [
            "productbuild",
            "--distribution",
            str(distribution),
            "--resources",
            str(resources),
            "--package-path",
            str(components),
            str(output),
        ],
        check=True,
    )
    shutil.copyfile(distribution, ROOT / "storage/macos-tests/Distribution.xml")
    distribution.unlink()
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("component", "universal"))
    parser.add_argument("--app", type=Path)
    parser.add_argument("--architecture", choices=("arm64", "x86_64"))
    parser.add_argument("--components", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "darwin":
        raise SystemExit("Build Installer packages on macOS.")
    if args.mode == "component":
        if not args.app or not args.architecture:
            parser.error("component requires --app and --architecture")
        output = component(args.app.resolve(), args.architecture, args.output.resolve())
    else:
        if not args.components:
            parser.error("universal requires --components")
        (ROOT / "storage/macos-tests").mkdir(parents=True, exist_ok=True)
        output = universal(args.components.resolve(), args.output.resolve())
    print(json.dumps({"package": str(output), "bytes": output.stat().st_size}))


if __name__ == "__main__":
    main()
