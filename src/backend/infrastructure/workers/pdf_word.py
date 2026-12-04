"""Восстановление вёрстки PDF в DOCX готовым движком pdf2docx."""

import logging
import sys

import pymupdf

from infrastructure.config import MAX_PIXELS
from infrastructure.engines.pdf_progress import LayoutProgress


def main(source: str, output: str) -> None:
    with pymupdf.open(source) as document:
        if document.is_encrypted and not document.authenticate(""):
            raise ValueError("PDF requires a password")
        convert_document(document, output)


def convert_document(document, output, start=0, end=None):
    from pdf2docx import Converter

    progress = LayoutProgress()
    logging.getLogger().addHandler(progress)
    converter = None
    try:
        # Движок растеризует отдельные графические фрагменты. Ограничиваем
        # геометрию до запуска разбора, чтобы огромная страница не съела память.
        for index in range(start, len(document) if end is None else end + 1):
            page = document[index]
            if page.rect.width * page.rect.height * 4 > MAX_PIXELS:
                raise ValueError("PDF page is too large for layout reconstruction")
        # PDF с ограничениями печати/копирования может открываться без пароля.
        # pdf2docx считает такой PDF закрытым даже после authenticate("").
        converter = (
            Converter(stream=document.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE))
            if document.metadata.get("encryption") or not document.name
            else Converter(document.name)
        )
        converter.convert(
            output,
            start=start,
            end=None if end is None else end + 1,
            multi_processing=False,
            ignore_page_error=False,
        )
    finally:
        if converter is not None:
            converter.close()
        logging.getLogger().removeHandler(progress)


if __name__ == "__main__":
    main(*sys.argv[1:])
