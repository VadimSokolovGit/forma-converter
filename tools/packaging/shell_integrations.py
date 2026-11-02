"""Declarative OS integration used by native installers; never executed as shell code."""

ACTIONS = [
    ("open", "Открыть в Forma"),
    ("jpeg", "В JPEG"),
    ("pdf", "В PDF"),
    ("photo", "Уменьшить фото"),
]


def windows_entries(executable):
    root = r"Software\Classes\*\shell\Forma"
    entries = [
        (root, "MUIVerb", "Конвертировать в Forma"),
        (root, "MultiSelectModel", "Player"),
        (root, "Icon", executable),
        (root, "ExtendedSubCommandsKey", "Forma.Commands"),
    ]
    for index, (profile, label) in enumerate(ACTIONS):
        key = rf"Software\Classes\Forma.Commands\shell\{index:02d}-{profile}"
        entries += [
            (key, "MUIVerb", label),
            (key, "MultiSelectModel", "Player"),
            (
                key + r"\command",
                None,
                f'"{executable}" --shell-profile {profile} -- "%1"',
            ),
        ]
    return entries


def windows_compression_entries(executable):
    root = r"Software\Classes\*\shell\FormaCompress"
    return [
        (root, "MUIVerb", "Сжать через Forma"),
        (root, "MultiSelectModel", "Player"),
        (root, "Icon", executable),
        (root + r"\command", None, f'"{executable}" --shell-profile compress -- "%1"'),
    ]


def windows_openwith_entries(executable, extensions):
    application = r"Software\Classes\Applications\Forma.exe"
    progid = r"Software\Classes\Forma.File"
    command = f'"{executable}" --shell-profile open -- "%1"'
    entries = [
        (application, "FriendlyAppName", "Forma"),
        (application + r"\DefaultIcon", None, f'"{executable}",0'),
        (application + r"\shell\open\command", None, command),
        (progid, None, "Файл для Forma"),
        (progid + r"\DefaultIcon", None, f'"{executable}",0'),
        (progid + r"\shell\open\command", None, command),
    ]
    for extension in sorted(set(extensions)):
        entries.append((application + r"\SupportedTypes", "." + extension, ""))
        entries.append(
            (rf"Software\Classes\.{extension}\OpenWithProgids", "Forma.File", "")
        )
    return entries


def mac_info():
    return {
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Files for Forma",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.data"],
            }
        ],
        "NSServices": [
            {
                "NSMenuItem": {
                    "default": "Конвертировать в Forma"
                    if profile == "open"
                    else f"Forma: {label}"
                },
                "NSMessage": "openForma",
                "NSPortName": "Forma",
                "NSUserData": profile,
                "NSSendTypes": ["NSFilenamesPboardType", "public.file-url"],
                "NSSendFileTypes": ["public.data"],
                "NSRequiredContext": {},
            }
            for profile, label in ACTIONS
        ],
    }
