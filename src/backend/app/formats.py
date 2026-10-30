"""Явная матрица преобразований: один источник правды для API и интерфейса."""

from app.dependencies import capabilities

RAWS = ("raw", "dng", "cr2", "cr3", "nef", "nrw", "arw", "orf", "raf", "rw2", "pef", "srw")
IMAGES = (
    "jpg",
    "jpeg",
    "png",
    "webp",
    "gif",
    "bmp",
    "tif",
    "tiff",
    "ico",
    "avif",
    "heic",
    "heif",
    "svg",
    *RAWS,
)
IMAGE_TARGETS = ("jpg", "png", "webp", "gif", "bmp", "tiff", "ico", "avif")
DOCUMENTS = ("docx", "doc", "odt", "rtf", "txt")
SHEETS = ("xlsx", "xls", "ods", "csv", "tsv")
SLIDES = ("pptx", "ppt", "odp")
AUDIO = ("mp3", "wav", "flac", "aac", "ogg", "m4a", "opus", "aiff", "wma")
VIDEO = ("mp4", "mkv", "mov", "avi", "webm", "m4v", "wmv", "mpeg", "mpg", "3gp")
DATA = ("csv", "tsv", "xlsx", "json")
MARKUP = ("html", "htm", "md", "markdown")
BOOKS = ("epub", "fb2", "mobi", "azw3")
ARCHIVES = ("zip", "7z", "tar", "tgz", "gz", "bz2", "xz")
GROUPS = {
    "images": ("Изображения", IMAGES),
    "documents": ("Документы", (*DOCUMENTS, *MARKUP)),
    "pdf": ("PDF", ("pdf",)),
    "spreadsheets": ("Таблицы и данные", (*SHEETS, "json")),
    "presentations": ("Презентации", SLIDES),
    "audio": ("Аудио", AUDIO),
    "video": ("Видео", VIDEO),
    "ebooks": ("Электронные книги", BOOKS),
    "archives": ("Архивы", ARCHIVES),
}


def engine_for(source: str, target: str) -> str | None:
    if source in ARCHIVES and target in ARCHIVES:
        return "archives"
    if (source in ("mobi", "azw3") and target in (*BOOKS, "pdf", "docx", "txt", "html")) or (
        target in ("mobi", "azw3") and source in (*BOOKS, *MARKUP, "docx", "txt", "pdf")
    ):
        return "ebooks"
    if (source in (*MARKUP, "epub", "fb2") and target in (*MARKUP, "epub", "fb2", "pdf", "docx", "txt")) or (
        source in ("docx", "txt", "odt", "rtf") and target in (*MARKUP, "epub", "fb2")
    ):
        return "markup"
    if source in IMAGES and target in ("txt", "docx"):
        return "ocr"
    if source in IMAGES and target in (*IMAGE_TARGETS, "pdf"):
        return "images"
    if source == "pdf" and target in ("png", "jpg", "webp", "tiff", "txt", "docx", "pdf"):
        return "pdf"
    if source in DATA and target in DATA:
        return "data"
    if source in DOCUMENTS and target in (*DOCUMENTS, "pdf"):
        return "document"
    if source in SHEETS and target in (*SHEETS, "pdf"):
        return "spreadsheet"
    if source in SLIDES and target in (*SLIDES, "pdf"):
        return "presentation"
    if (source in AUDIO and target in AUDIO) or (source in VIDEO and target in (*VIDEO, *AUDIO, "gif")):
        return "media"
    return None


def catalog() -> dict:
    engines = capabilities()
    extensions = sorted({ext for _, exts in GROUPS.values() for ext in exts})
    conversions = {}
    for source in extensions:
        conversions[source] = []
        for target in extensions:
            engine = engine_for(source, target)
            if engine and (source != target or source == "pdf"):
                conversions[source].append(
                    {
                        "extension": target,
                        "engine": engine,
                        "available": engines[engine]["available"],
                    }
                )
    return {
        "groups": [{"id": key, "name": name, "extensions": exts} for key, (name, exts) in GROUPS.items()],
        "conversions": conversions,
        "engines": engines,
        "features": {
            "scan_editor": True,
            "archive_selection": True,
            "compression_target_size": True,
            "compression_total_size": True,
        },
        "limits": {"files": 20, "file_mb": 100, "total_mb": 500, "retention_minutes": 60},
    }
