"""Inspect or clone an MSI upgrade fixture using the native Windows Installer API."""

import argparse
import json
import shutil
import uuid
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
import msilib  # noqa: E402


def values(database, sql):
    view = database.OpenView(sql)
    view.Execute(None)
    result = []
    while record := view.Fetch():
        result.append([record.GetString(index) for index in range(1, record.GetFieldCount() + 1)])
    view.Close()
    return result


def inspect(path):
    database = msilib.OpenDatabase(str(path.resolve()), msilib.MSIDBOPEN_READONLY)
    properties = dict(values(database, "SELECT `Property`, `Value` FROM `Property`"))
    media = values(database, "SELECT `Cabinet` FROM `Media`")
    return {
        "product_code": properties["ProductCode"],
        "version": properties["ProductVersion"],
        "name": properties["ProductName"],
        "scope": properties.get("ALLUSERS", "per-user"),
        "media": [row[0] for row in media],
        "embedded_only": all(row[0].startswith("#") for row in media),
        "features": values(database, "SELECT `Feature`, `Title` FROM `Feature`"),
        "binary_entries": values(database, "SELECT `Name` FROM `Binary`"),
        "upgrade_schedule": values(
            database,
            "SELECT `Sequence` FROM `InstallExecuteSequence` WHERE `Action`='RemoveExistingProducts'",
        ),
        "product_properties": {name: properties.get(name) for name in ("MSIFASTINSTALL", "WIXUI_INSTALLDIR")},
    }


def clone_upgrade(source, target, version):
    original = inspect(source)
    if original["name"] != "Forma Installer Test":
        raise RuntimeError("Only isolated MSI test packages can be cloned")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    database = msilib.OpenDatabase(str(target.resolve()), msilib.MSIDBOPEN_TRANSACT)
    code = "{" + str(uuid.uuid4()).upper() + "}"
    for name, value in (("ProductCode", code), ("ProductVersion", version)):
        if any(character in value for character in ("'", ";")):
            raise ValueError("Invalid MSI fixture value")
        view = database.OpenView(f"UPDATE `Property` SET `Value`='{value}' WHERE `Property`='{name}'")
        view.Execute(None)
        view.Close()
    # Match the bounds WiX would generate for a genuinely newer package.
    columns = (
        "UpgradeCode",
        "VersionMin",
        "VersionMax",
        "Language",
        "Attributes",
        "Remove",
        "ActionProperty",
    )
    rows = values(database, "SELECT " + ",".join(f"`{name}`" for name in columns) + " FROM `Upgrade`")
    for row in rows:
        data = dict(zip(columns, row))
        action = data["ActionProperty"]
        if action not in ("WIX_UPGRADE_DETECTED", "WIX_DOWNGRADE_DETECTED"):
            continue
        data["VersionMax" if action == "WIX_UPGRADE_DETECTED" else "VersionMin"] = version
        # Version bounds are part of the primary key and cannot be updated in-place.
        view = database.OpenView(f"DELETE FROM `Upgrade` WHERE `ActionProperty`='{action}'")
        view.Execute(None)
        view.Close()
        present = {key: value for key, value in data.items() if value}
        names = ",".join(f"`{name}`" for name in present)
        literals = ",".join(
            value if name == "Attributes" else "'" + value.replace("'", "''") + "'"
            for name, value in present.items()
        )
        view = database.OpenView(f"INSERT INTO `Upgrade` ({names}) VALUES ({literals})")
        view.Execute(None)
        view.Close()
    summary = database.GetSummaryInformation(1)
    summary.SetProperty(9, "{" + str(uuid.uuid4()).upper() + "}")
    summary.Persist()
    database.Commit()
    return {"product_code": code, "version": version}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--clone", type=Path)
    parser.add_argument("--version", default="1.2.15")
    args = parser.parse_args()
    result = clone_upgrade(args.path, args.clone, args.version) if args.clone else inspect(args.path)
    print(json.dumps(result, indent=2))
