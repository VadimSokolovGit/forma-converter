"""Generate a native, per-user MSI with one embedded cabinet per feature."""

import argparse
import hashlib
import json
import sys
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.build.project_metadata import application_version  # noqa: E402
from tools.packaging.installer_layout import inventory  # noqa: E402
from tools.packaging.shell_integrations import (  # noqa: E402
    windows_compression_entries,
    windows_entries,
    windows_openwith_entries,
)

NS = "http://wixtoolset.org/schemas/v4/wxs"
ET.register_namespace("", NS)
UPGRADE = "BA3B5AF1-23E8-4C1B-9A2D-578B1531B852"
TEST_UPGRADE = "AF59219D-CC39-4AB7-8C59-C86DDA059668"
LABELS = {
    "core": (
        "Основное приложение",
        "Изображения, PDF, таблицы и архивы. Обязательная часть.",
    ),
    "media": (
        "Аудио и видео — FFmpeg",
        "Преобразование аудио и видео, изменение размера и качества.",
    ),
    "markup": (
        "Документы и разметка — Pandoc",
        "Markdown, HTML, EPUB и другие направления Pandoc.",
    ),
    "ocr": (
        "OCR — распознавание текста",
        "Распознавание русского и английского текста в фотографиях и PDF.",
    ),
    "books": ("Электронные книги — Calibre", "MOBI, AZW3 и другие форматы Calibre."),
}


def node(parent, tag, **attributes):
    return ET.SubElement(
        parent, f"{{{NS}}}{tag}", {key: str(value) for key, value in attributes.items()}
    )


def identity(text):
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def generate(version: str, test: bool):
    scope = "test" if test else "release"
    folder = ROOT / "release/desktop/Forma"
    groups = inventory(folder)
    wix = ET.Element(f"{{{NS}}}Wix")
    product_code = str(uuid.uuid5(uuid.NAMESPACE_URL, f"forma-msi:{scope}:{version}"))
    package = node(
        wix,
        "Package",
        Name="Forma" if not test else "Forma Installer Test",
        Manufacturer="Forma",
        Version=version,
        Language="1049",
        Codepage="1251",
        UpgradeCode=TEST_UPGRADE if test else UPGRADE,
        ProductCode=product_code,
        Scope="perUser",
        InstallerVersion="500",
        Compressed="yes",
    )
    node(
        package,
        "MajorUpgrade",
        DowngradeErrorMessage="Уже установлена более новая версия Forma.",
        Schedule="afterInstallExecute",
        MigrateFeatures="yes",
    )
    node(package, "Property", Id="MSIRESTARTMANAGERCONTROL", Value="DisableShutdown")
    node(package, "Property", Id="WIXUI_INSTALLDIR", Value="INSTALLFOLDER")
    node(package, "Property", Id="INSTALLLEVEL", Value="1")
    node(package, "Property", Id="MSIFASTINSTALL", Value="6")
    legacy_path = (
        "Software\\Forma\\InstallerTests\\Legacy"
        if test
        else (
            "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
            "{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1"
        )
    )
    legacy = node(package, "Property", Id="LEGACYINNO", Secure="yes")
    node(
        legacy,
        "RegistrySearch",
        Id="LegacyVersion",
        Root="HKCU",
        Key=legacy_path,
        Name="DisplayVersion",
        Type="raw",
        Bitness="always64",
    )
    for suffix, root, bitness in (
        ("User32", "HKCU", "always32"),
        ("User64", "HKCU", "always64"),
        ("Machine32", "HKLM", "always32"),
        ("Machine64", "HKLM", "always64"),
    ):
        prop = node(package, "Property", Id="WEBVIEW" + suffix.upper(), Secure="yes")
        node(
            prop,
            "RegistrySearch",
            Id="Webview" + suffix,
            Root=root,
            Key="Software\\Microsoft\\EdgeUpdate\\Clients\\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
            Name="pv",
            Type="raw",
            Bitness=bitness,
        )
    helper = (
        ROOT
        / "storage/build/msi"
        / ("InstallerHelperTest.exe" if test else "InstallerHelper.exe")
    )
    node(package, "Binary", Id="InstallerHelper", SourceFile=helper)
    node(
        package,
        "CustomAction",
        Id="RemoveLegacy",
        BinaryRef="InstallerHelper",
        ExeCommand="--remove-legacy",
        Execute="immediate",
        Return="check",
    )
    node(package, "CustomAction", Id="ClearLegacy", Property="LEGACYINNO", Value="")
    node(
        package,
        "CustomAction",
        Id="InstallWebview",
        BinaryRef="InstallerHelper",
        ExeCommand='--webview "[#WebviewOfflineFile]"',
        Execute="deferred",
        Impersonate="yes",
        Return="check",
    )
    sequence = node(package, "InstallExecuteSequence")
    runtime_missing = " AND ".join(
        f'(NOT {name} OR {name} = "0.0.0.0")'
        for name in (
            "WEBVIEWUSER32",
            "WEBVIEWUSER64",
            "WEBVIEWMACHINE32",
            "WEBVIEWMACHINE64",
        )
    )
    node(
        sequence,
        "Custom",
        Action="InstallWebview",
        After="InstallFiles",
        Condition='NOT REMOVE~="ALL" AND $WebviewStageComponent = 3',
    )
    node(
        package,
        "CustomAction",
        Id="CleanupWebview",
        BinaryRef="InstallerHelper",
        ExeCommand='--cleanup-webview "[#WebviewOfflineFile]"',
        Execute="immediate",
        Return="ignore",
    )
    node(
        sequence,
        "Custom",
        Action="CleanupWebview",
        After="InstallFinalize",
        Condition='NOT REMOVE~="ALL" AND $WebviewStageComponent = 3',
    )
    # CABs are stripped from Windows Installer's cached database; a large Binary is not.
    node(
        package,
        "Media",
        Id="6",
        Cabinet="webview.cab",
        EmbedCab="yes",
        CompressionLevel="mszip",
    )
    temp = node(package, "StandardDirectory", Id="TempFolder")
    stage = node(
        temp,
        "Directory",
        Id="WebviewStageFolder",
        Name=f"Forma-WebView2-{version}-{scope}",
    )
    prerequisite = node(
        stage,
        "Component",
        Id="WebviewStageComponent",
        Guid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"forma:{scope}:webview:{version}")),
        Bitness="always64",
        Condition=runtime_missing,
        Transitive="yes",
    )
    node(
        prerequisite,
        "File",
        Id="WebviewOfflineFile",
        DiskId="6",
        Source=ROOT
        / "storage/installer-assets/MicrosoftEdgeWebView2RuntimeInstallerX64.exe",
    )
    node(
        prerequisite,
        "RegistryValue",
        Root="HKCU",
        Key="Software\\Forma\\Installer"
        if not test
        else "Software\\Forma\\InstallerTests",
        Name="WebviewStage",
        Value=version,
        Type="string",
        KeyPath="yes",
    )
    node(
        prerequisite,
        "RemoveFolder",
        Id="RemoveWebviewStage",
        Directory="WebviewStageFolder",
        On="uninstall",
    )
    node(
        package,
        "Launch",
        Condition="Installed OR NOT LEGACYINNO OR UILevel = 5",
        Message=(
            "Прежняя EXE-версия Forma ещё установлена. Откройте мастер без тихого режима "
            "и подтвердите переход на MSI."
        ),
    )
    node(
        package,
        "Launch",
        Condition="VersionNT64",
        Message="Для Forma нужна 64-битная Windows.",
    )
    local = node(package, "StandardDirectory", Id="LocalAppDataFolder")
    programs = node(local, "Directory", Id="FormaPrograms", Name="Programs")
    install = node(
        programs,
        "Directory",
        Id="INSTALLFOLDER",
        Name="Forma" if not test else "FormaInstallerTest",
    )
    install_key = (
        "Software\\Forma\\Installer" if not test else "Software\\Forma\\InstallerTests"
    )
    location = node(package, "Property", Id="INSTALLFOLDER", Secure="yes")
    node(
        location,
        "RegistrySearch",
        Id="PreviousInstallFolder",
        Root="HKCU",
        Key=install_key,
        Name="InstallDir",
        Type="raw",
        Bitness="always64",
    )
    location_component = node(
        install,
        "Component",
        Id="FormaLocation",
        Guid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"forma:{scope}:location")),
        Bitness="always64",
    )
    node(
        location_component,
        "RegistryValue",
        Root="HKCU",
        Key=install_key,
        Name="InstallDir",
        Value="[INSTALLFOLDER]",
        Type="string",
        KeyPath="yes",
    )
    directories = {".": install}

    def directory(relative: Path):
        key = relative.as_posix()
        if key not in directories:
            parent = directory(relative.parent)
            directories[key] = node(
                parent, "Directory", Id="D" + identity(key), Name=relative.name
            )
        return directories[key]

    file_ids = {}
    for disk, (name, entries) in enumerate(groups.items(), 1):
        node(
            package,
            "Media",
            Id=disk,
            Cabinet=name + ".cab",
            EmbedCab="yes",
            CompressionLevel="mszip",
        )
        title, description = LABELS[name]
        feature = node(
            package,
            "Feature",
            Id=name,
            Title=title,
            Description=description,
            Level="1" if name == "core" else "200",
            AllowAdvertise="no",
            AllowAbsent="no" if name == "core" else "yes",
            Display="expand",
        )
        for entry in entries:
            path = Path(entry["path"])
            key = identity(entry["path"])
            component_id, file_id = "C" + key, "F" + key
            file_ids[entry["path"]] = file_id
            component = node(
                directory(path.parent),
                "Component",
                Id=component_id,
                Guid=str(
                    uuid.uuid5(uuid.NAMESPACE_URL, f"forma:{scope}:{entry['path']}")
                ),
                Bitness="always64",
            )
            node(component, "File", Id=file_id, Source=folder / path, DiskId=disk)
            registry = (
                "Software\\Forma\\Installer"
                if not test
                else "Software\\Forma\\InstallerTests"
            )
            node(
                component,
                "RegistryValue",
                Root="HKCU",
                Key=registry + "\\Files",
                Name=key,
                Value=version,
                Type="string",
                KeyPath="yes",
            )
            node(feature, "ComponentRef", Id=component_id)
    for key, value in directories.items():
        node(
            location_component,
            "RemoveFolder",
            Id="RF" + identity(key),
            Directory=value.attrib["Id"],
            On="uninstall",
        )
    node(package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="FormaLocation")
    node(package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="WebviewStageComponent")
    if not test:
        integration = node(
            install,
            "Component",
            Id="FormaShellIntegration",
            Guid="C9F68137-4C70-4F6A-819B-F24BFB11BE90",
            Bitness="always64",
        )
        for index, (key, name, value) in enumerate(
            windows_entries("[#" + file_ids["Forma.exe"] + "]")
        ):
            attributes = {"Root": "HKCU", "Key": key, "Value": value, "Type": "string"}
            if name is not None:
                attributes["Name"] = name
            if index == 0:
                attributes["KeyPath"] = "yes"
            node(integration, "RegistryValue", **attributes)
        node(
            package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="FormaShellIntegration"
        )
    if not test:
        compression = node(
            install,
            "Component",
            Id="FormaCompressionShellIntegration",
            Guid="347BB7A6-20FC-4935-AB12-2A3995C06B28",
            Bitness="always64",
        )
        for index, (key, name, value) in enumerate(
            windows_compression_entries("[#" + file_ids["Forma.exe"] + "]")
        ):
            attributes = {"Root": "HKCU", "Key": key, "Value": value, "Type": "string"}
            if name is not None:
                attributes["Name"] = name
            if index == 0:
                attributes["KeyPath"] = "yes"
            node(compression, "RegistryValue", **attributes)
        node(
            package.find(f"{{{NS}}}Feature"),
            "ComponentRef",
            Id="FormaCompressionShellIntegration",
        )
    if not test:
        import sys

        sys.path.insert(0, str(ROOT / "src/backend"))
        from app.inspection import SUPPORTED_INPUTS

        openwith = node(
            install,
            "Component",
            Id="FormaOpenWith",
            Guid="02825A09-A5A5-4FEC-B311-F578A93EE305",
            Bitness="always64",
        )
        for index, (key, name, value) in enumerate(
            windows_openwith_entries(
                "[#" + file_ids["Forma.exe"] + "]", SUPPORTED_INPUTS
            )
        ):
            attributes = {"Root": "HKCU", "Key": key, "Value": value, "Type": "string"}
            if name is not None:
                attributes["Name"] = name
            if index == 0:
                attributes["KeyPath"] = "yes"
            node(openwith, "RegistryValue", **attributes)
        node(package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="FormaOpenWith")
    if not test:
        icon = ROOT / "src/frontend/assets/forma.ico"
        node(package, "Icon", Id="FormaIcon", SourceFile=icon)
        node(package, "Property", Id="ARPPRODUCTICON", Value="FormaIcon")
        menu = node(package, "StandardDirectory", Id="ProgramMenuFolder")
        menu_dir = node(menu, "Directory", Id="FormaMenu", Name="Forma")
        shortcuts = node(
            menu_dir,
            "Component",
            Id="FormaShortcuts",
            Guid="317D9256-3B13-4691-BC20-F8B4F7DF8BDA",
            Bitness="always64",
        )
        node(
            shortcuts,
            "Shortcut",
            Id="FormaMenuShortcut",
            Name="Forma",
            Target="[#" + file_ids["Forma.exe"] + "]",
            WorkingDirectory="INSTALLFOLDER",
            Icon="FormaIcon",
        )
        node(
            shortcuts,
            "RemoveFolder",
            Id="FormaMenuCleanup",
            Directory="FormaMenu",
            On="uninstall",
        )
        node(
            shortcuts,
            "RegistryValue",
            Root="HKCU",
            Key="Software\\Forma\\Installer",
            Name="Shortcuts",
            Value=version,
            Type="string",
            KeyPath="yes",
        )
        node(package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="FormaShortcuts")
        desktop = node(package, "StandardDirectory", Id="DesktopFolder")
        shortcut = node(
            desktop,
            "Component",
            Id="FormaDesktopShortcut",
            Guid="5E96D5F7-576F-4291-8308-19CB557C1B68",
            Bitness="always64",
        )
        node(
            shortcut,
            "Shortcut",
            Id="FormaDesktopLink",
            Name="Forma",
            Target="[#" + file_ids["Forma.exe"] + "]",
            WorkingDirectory="INSTALLFOLDER",
            Icon="FormaIcon",
        )
        node(
            shortcut,
            "RegistryValue",
            Root="HKCU",
            Key="Software\\Forma\\Installer",
            Name="DesktopShortcut",
            Value=version,
            Type="string",
            KeyPath="yes",
        )
        node(
            package.find(f"{{{NS}}}Feature"), "ComponentRef", Id="FormaDesktopShortcut"
        )
    node(package, "UIRef", Id="FormaUI")
    destination = ROOT / "storage/build/msi"
    destination.mkdir(parents=True, exist_ok=True)
    source = destination / ("test.wxs" if test else "release.wxs")
    ET.indent(wix)
    ET.ElementTree(wix).write(source, encoding="utf-8", xml_declaration=True)
    metadata = {
        "version": version,
        "test": test,
        "product_code": "{" + product_code.upper() + "}",
        "source": str(source),
        "features": {
            key: {"bytes": sum(e["size"] for e in entries), "files": len(entries)}
            for key, entries in groups.items()
        },
    }
    source.with_suffix(".json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default=application_version())
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    generate(args.version, args.test)
