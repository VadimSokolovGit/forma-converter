"""User-facing names in the single offline installer."""

import sys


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
