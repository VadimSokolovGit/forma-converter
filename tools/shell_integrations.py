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
