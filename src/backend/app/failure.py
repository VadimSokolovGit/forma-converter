"""Причина ошибки и конкретное следующее действие."""

from app.errors import ConversionError


def describe(error: Exception) -> dict:
    message = str(error)
    text = message.lower()
    advice = "Откройте исходник в обычной программе, сохраните новую копию и загрузите её повторно."
    code = "conversion_failed"
    if "парол" in text or "password" in text:
        advice, code = "Снимите защиту паролем и загрузите незашифрованную копию.", "password_protected"
    elif "установите компонент forma" in text:
        advice, code = message, "engine_missing"
    elif "кодировк" in text:
        advice, code = (
            "Выберите UTF-8 в параметрах кодировки результата и повторите задание.", "encoding_error"
        )
    elif "исходный файл изменился" in text or "исходный файл перемещён" in text:
        advice, code = "Добавьте исходный файл заново, затем повторите преобразование.", "source_changed"
    elif "нет листа" in text:
        advice, code = "Выберите лист из списка или включите экспорт всех листов.", "sheet_missing"
    elif "ocr" in text:
        advice, code = (
            "Проверьте язык OCR. Используйте чёткий скан около 300 DPI "
            "без обрезанного текста и сильного наклона.",
            "ocr_failed",
        )
    elif "не найден" in text or "установите" in text or "запустить движок" in text:
        advice, code = (
            "Проверьте движок во вкладке «Форматы». Для Office установите LibreOffice или Microsoft Office.",
            "engine_missing",
        )
    elif "нет звуковой" in text:
        advice, code = "Выберите видеоформат результата либо исходный файл, в котором есть звук.", "no_audio"
    elif "несовместим" in text and "контейнер" in text:
        advice, code = (
            "Выберите автоматическую обработку, перекодирование или совместимый контейнер, например MKV.",
            "container_incompatible",
        )
    elif "время обработки" in text or "нет продвижения обработки" in text:
        advice, code = (
            "Разделите документ, уменьшите разрешение или попробуйте файл меньшего размера.",
            "timeout",
        )
    elif "слишком" in text or "максимум" in text:
        advice, code = (
            "Уменьшите изображение, разделите документ на части или сократите число строк таблицы.",
            "limit_exceeded",
        )
    elif isinstance(error, PermissionError):
        message, advice, code = (
            "Нет доступа к файлу или папке.",
            "Закройте файл в других программах и проверьте права на папку.",
            "access_denied",
        )
    elif isinstance(error, OSError) and (getattr(error, "winerror", None) == 112 or error.errno == 28):
        message, advice, code = (
            "Недостаточно свободного места на диске.",
            "Освободите место на диске приложения и в папке результатов, затем повторите задание.",
            "disk_full",
        )
    elif not isinstance(error, ConversionError):
        message, code = (
            "Не удалось прочитать исходник: файл повреждён или не соответствует расширению.",
            "invalid_file",
        )
    return {"message": message, "action": advice, "code": code}
