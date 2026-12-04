"""Read-only verification of native shell commands in the packaged Windows MSI."""

import argparse
import json
import msilib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PyInstaller.archive.readers import CArchiveReader  # noqa: E402

from tools.build.project_metadata import application_version  # noqa: E402
from tools.diagnostics.msi_info import values  # noqa: E402


def main():
    version = application_version()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", type=Path)
    args = parser.parse_args()
    path = args.installer or ROOT.parent / f"Установщик/Forma-Setup-{version}-x64.msi"
    database = msilib.OpenDatabase(str(path), msilib.MSIDBOPEN_READONLY)
    rows = values(
        database, "SELECT `Root`, `Key`, `Name`, `Value`, `Component_` FROM `Registry`"
    )
    shell = [r for r in rows if r[4] == "FormaShellIntegration"]
    assert len(shell) == 16, shell
    assert all(r[0] == "1" and r[1].startswith("Software\\Classes\\") for r in shell)
    openwith = [r for r in rows if r[4] == "FormaOpenWith"]
    assert openwith and all(r[0] == "1" for r in openwith)
    assert not any("UserChoice" in r[1] for r in openwith)
    assert any(
        r[1].endswith(r"Applications\Forma.exe") and r[2] == "FriendlyAppName"
        for r in openwith
    )
    assert any(
        r[1] == r"Software\Classes\.docx\OpenWithProgids" and r[2] == "Forma.File"
        for r in openwith
    )
    assert not any(r[1] == r"Software\Classes\.docx" for r in openwith)
    commands = [r[3] for r in shell if r[1].endswith("\\command")]
    assert len(commands) == 4 and all(' -- "%1"' in command for command in commands)
    compression = [r for r in rows if r[4] == "FormaCompressionShellIntegration"]
    assert len(compression) == 4 and all(r[0] == "1" for r in compression)
    assert any(r[2] == "MUIVerb" and r[3] == "Сжать через Forma" for r in compression)
    compression_commands = [r[3] for r in compression if r[1].endswith("\\command")]
    assert (
        len(compression_commands) == 1
        and ' --shell-profile compress -- "%1"' in compression_commands[0]
    )
    commands += compression_commands
    file_ids = {row[0] for row in values(database, "SELECT `File` FROM `File`")}
    assert all(
        re.search(r"\[#([^]]+)\]", command)[1] in file_ids for command in commands
    )
    links = values(
        database,
        "SELECT `Feature_` FROM `FeatureComponents` WHERE `Component_`='FormaShellIntegration'",
    )
    assert len(links) == 1
    compression_links = values(
        database,
        "SELECT `Feature_` FROM `FeatureComponents` WHERE `Component_`='FormaCompressionShellIntegration'",
    )
    assert compression_links == links
    archive = CArchiveReader(
        str(ROOT / "release/desktop/Forma/Forma.exe")
    ).open_embedded_archive("PYZ.pyz")
    for name in ("forma_desktop.shell_intake", "forma_desktop.bridge"):
        assert archive.extract(name)
    print(
        json.dumps(
            {
                "passed": True,
                "registry_rows": len(shell) + len(compression),
                "compression_registry_rows": len(compression),
                "openwith_rows": len(openwith),
                "docx_openwith": True,
                "commands": len(commands),
                "compress_from_explorer": True,
                "scope": "HKCU",
                "feature": links[0][0],
                "frozen_shell_modules": True,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
