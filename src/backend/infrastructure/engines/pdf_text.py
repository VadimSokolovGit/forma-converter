"""Один предварительный анализ PDF для текста, вёрстки и OCR. Только worker."""

from dataclasses import dataclass

import pymupdf
from domain.errors import ConversionError

from infrastructure.config import MAX_PAGES
from infrastructure.processes.execution import report


@dataclass
class PageAnalysis:
    texts: list[str]
    scans: list[bool]


def analyze(document, force=False):
    if document.is_encrypted and not document.authenticate(""):
        raise ConversionError("PDF защищён паролем. Сначала сохраните копию без пароля.", code="pdf_password")
    if not 0 < len(document) <= MAX_PAGES:
        raise ConversionError(
            f"В PDF допускается от 1 до {MAX_PAGES} страниц.",
            code="pdf_pages_range",
            parameters={"maximum": MAX_PAGES},
        )
    texts, scans = [], []
    for index, page in enumerate(document):
        report(
            None,
            f"Анализ PDF · страница {index + 1}/{len(document)}",
            code="progress_pdf_analyze_page",
            parameters={"page": index + 1, "total": len(document)},
        )
        text = "" if force else page.get_text(sort=True).strip()
        texts.append(text)
        # Пустая страница без содержимого не требует распознавания.
        scans.append(force or (not text and bool(page.get_contents() or page.first_annot is not None)))
    return PageAnalysis(texts, scans)


def convert(source, output, target, options):
    with pymupdf.open(source) as document:
        analysis = analyze(document, options.ocr_mode == "always")
        use_ocr = options.ocr_mode != "off" and any(analysis.scans)
        if use_ocr:
            from infrastructure.engines.ocr_resources import INSTALL_HINT, INSTALL_HINT_INFO, available

            if not available():
                raise ConversionError(
                    "OCR недоступен. " + INSTALL_HINT,
                    code="ocr_engine_missing",
                    parameters={"hint": INSTALL_HINT, "hint_info": INSTALL_HINT_INFO},
                )
            from infrastructure.workers.ocr import process_pdf

            process_pdf(document, analysis, output, target, options.ocr_language, options.ocr_profile)
        elif not any(analysis.texts):
            raise ConversionError(
                "В PDF нет текстового слоя. Включите OCR для распознавания скана.", code="pdf_ocr_required"
            )
        elif target == "txt":
            output.write_text("\n\n".join(analysis.texts), encoding="utf-8")
        else:
            from infrastructure.workers.pdf_word import convert_document

            convert_document(document, output)
    return [output]
