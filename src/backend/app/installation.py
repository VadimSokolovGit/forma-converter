"""User-facing names in the single offline installer."""

import sys

COMPONENT_NAMES = {
    "ocr": "OCR — распознавание текста",
    "media": "Аудио и видео — FFmpeg",
    "markup": "Документы и разметка — Pandoc",
    "ebooks": "Электронные книги — Calibre",
}


def component_hint_info(component: str) -> dict:
    """Stable identity plus the exact installer option label for the user's platform."""
    return {
        "code": "hint_component_mac" if sys.platform == "darwin" else "hint_component_windows",
        "parameters": {
            "name": COMPONENT_NAMES[component],
            "component": COMPONENT_NAMES[component],
            "component_info": {"code": "component_" + component, "parameters": {}},
        },
    }


def component_hint(name: str) -> str:
    if sys.platform == "darwin":
        return (
            f"Компонент Forma {name} недоступен. Установите полную Mac-версию Forma "
            "из DMG и перезапустите приложение."
        )
    return (
        f"Установите компонент Forma {name}: откройте установщик Forma и отметьте «{name}» "
        "на экране компонентов. Если Forma уже установлена, сначала выберите «Изменить». "
        "Затем перезапустите Forma."
    )
