"""Safe failures and concrete next actions selected by stable identity or exception type."""

from domain.errors import ConversionError
from domain.failure_categories import ERROR_CATEGORIES, MESSAGE_AS_ACTION

ADVICE = {
    "conversion_failed": (
        "Откройте исходник в обычной программе, сохраните новую копию и загрузите её повторно."
    ),
    "invalid_file": "Откройте исходник в обычной программе, сохраните новую копию и загрузите её повторно.",
    "password_protected": "Снимите защиту паролем и загрузите незашифрованную копию.",
    "encoding_error": "Выберите UTF-8 в параметрах кодировки результата и повторите задание.",
    "source_changed": "Добавьте исходный файл заново, затем повторите преобразование.",
    "sheet_missing": "Выберите лист из списка или включите экспорт всех листов.",
    "ocr_failed": (
        "Проверьте язык OCR. Используйте чёткий скан около 300 DPI без обрезанного текста и сильного наклона."
    ),
    "engine_missing": (
        "Проверьте движок во вкладке «Форматы». Для Office установите LibreOffice или Microsoft Office."
    ),
    "no_audio": "Выберите видеоформат результата либо исходный файл, в котором есть звук.",
    "container_incompatible": (
        "Выберите автоматическую обработку, перекодирование или совместимый контейнер, например MKV."
    ),
    "timeout": "Разделите документ, уменьшите разрешение или попробуйте файл меньшего размера.",
    "limit_exceeded": "Уменьшите изображение, разделите документ на части или сократите число строк таблицы.",
    "access_denied": "Закройте файл в других программах и проверьте права на папку.",
    "disk_full": "Освободите место на диске приложения и в папке результатов, затем повторите задание.",
}


def describe(error: Exception) -> dict:
    info = None
    message_code = getattr(error, "code", None)
    if isinstance(error, PermissionError):
        message, category = "Нет доступа к файлу или папке.", "access_denied"
    elif isinstance(error, OSError) and (getattr(error, "winerror", None) == 112 or error.errno == 28):
        message, category = "Недостаточно свободного места на диске.", "disk_full"
    elif not isinstance(error, ConversionError):
        message, category = (
            "Не удалось прочитать исходник: файл повреждён или не соответствует расширению.",
            "invalid_file",
        )
    else:
        message = str(error)
        category = ERROR_CATEGORIES.get(message_code, "conversion_failed")
        info = error.error_info
    if info is None and category in ("invalid_file", "access_denied", "disk_full"):
        info = {"code": "failure_" + category, "parameters": {}}
    result = {"message": message, "action": ADVICE[category], "code": category}
    if info is not None:
        result["message_info"] = info
    if isinstance(error, ConversionError) and message_code in MESSAGE_AS_ACTION:
        result["action"] = message
        if info is not None:
            result["action_info"] = info
    else:
        result["action_info"] = {"code": "advice_" + category, "parameters": {}}
    return result
