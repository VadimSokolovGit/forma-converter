"""Адаптер готового ebook-convert из Calibre; DRM не снимается."""

from app.converters.process import run
from app.dependencies import calibre
from app.errors import ConversionError
from app.execution import report


def convert(source, output, target, options):
    executable = calibre()
    if not executable:
        from app.installation import component_hint

        raise ConversionError(component_hint("Электронные книги — Calibre"))
    report(None, "Преобразуем книгу · Calibre")
    prepared = source
    if source.suffix[1:].lower() in ("md", "markdown", "htm", "html"):
        from app.converters.markup import convert as markup

        prepared = output.parent / "book-input.html"
        markup(source, prepared, "html", options)
    actual = output if target in ("mobi", "azw3", "epub") else output.parent / "book-output.epub"
    from app.timeouts import DOCUMENT_TIMEOUT

    result = run([executable, str(prepared), str(actual)], check=False, timeout=DOCUMENT_TIMEOUT)
    if result.returncode or not actual.is_file():
        detail = (result.stdout + result.stderr).decode(errors="replace").lower()
        if "drm" in detail or "encrypted" in detail:
            raise ConversionError("Книга защищена DRM. Используйте легально полученную копию без DRM.")
        raise ConversionError("Calibre не смог прочитать книгу. Проверьте файл и отсутствие DRM или пароля.")
    if actual != output:
        from app.converters.markup import convert as markup

        return markup(actual, output, target, options)
    return [output]
