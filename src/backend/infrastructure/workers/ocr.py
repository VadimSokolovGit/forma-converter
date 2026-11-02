"""Tesseract OCR, смешанные PDF и редактируемый Word. Только отдельный процесс."""

import io
import json
import logging
import math
import os
import sys
from copy import deepcopy
from pathlib import Path

import pymupdf
from domain.errors import ConversionError
from PIL import ImageOps

from infrastructure.config import MAX_PIXELS
from infrastructure.engines.converters.images import load_frames, rgb
from infrastructure.engines.ocr_resources import tessdata_dir
from infrastructure.processes.execution import report, warn

logger = logging.getLogger(__name__)


class OcrError(ConversionError):
    pass


class Recognizer:
    def __init__(self, language: str, profile: str = "quality"):
        import tesserocr

        self.lib = tesserocr
        self.dpi = 200 if profile == "fast" else 300
        self.fast = profile == "fast"
        # Tesseract на Windows не открывает UTF-8 пути к моделям через fopen.
        # Относительный ASCII-путь работает и в папке с русским названием.
        # Меняем cwd только здесь, внутри изолированного OCR-процесса.
        os.chdir(tessdata_dir())
        path = "."
        self.api = tesserocr.PyTessBaseAPI(
            path=path,
            lang=language,
            oem=tesserocr.OEM.LSTM_ONLY,
            psm=tesserocr.PSM.AUTO,
        )
        self.orientation = (
            None if self.fast else tesserocr.PyTessBaseAPI(path=path, lang="osd", psm=tesserocr.PSM.OSD_ONLY)
        )

    def close(self):
        self.api.End()
        if self.orientation is not None:
            self.orientation.End()

    def paragraphs(self, image) -> list[str]:
        tesserocr = self.lib
        image = rgb(image)
        try:
            image = ImageOps.autocontrast(ImageOps.grayscale(image))
            minimum = 1200 if self.fast else 1800
            if self.fast:
                image.thumbnail((2400, 2400))
            if max(image.size) < minimum:
                scale = min(3, minimum / max(image.size))
                image = image.resize((round(image.width * scale), round(image.height * scale)))
            if self.orientation is not None:
                self.orientation.SetImage(image)
                self.orientation.SetSourceResolution(self.dpi)
                try:
                    rotation = self.orientation.DetectOrientationScript()
                    if rotation and rotation["orient_conf"] >= 15 and rotation["orient_deg"]:
                        image = image.rotate(rotation["orient_deg"], expand=True, fillcolor=255)
                except RuntimeError:
                    logger.debug("Not enough text for orientation detection")
            self.api.SetImage(image)
            self.api.SetSourceResolution(self.dpi)
            self.api.Recognize()
            iterator = self.api.GetIterator()
            if iterator is None:
                return []
            paragraphs = []
            for paragraph in tesserocr.iterate_level(iterator, tesserocr.RIL.PARA):
                try:
                    text = (paragraph.GetUTF8Text(tesserocr.RIL.PARA) or "").strip()
                except RuntimeError as exc:
                    if "No text returned" not in str(exc):
                        raise OcrError(
                            "OCR не смог прочитать страницу. Проверьте качество скана.",
                            code="ocr_page_failed",
                        ) from exc
                    text = ""
                if text:
                    paragraphs.append(text)
            return paragraphs
        finally:
            self.api.Clear()
            if self.orientation is not None:
                self.orientation.Clear()
            image.close()


def text_document(paragraphs: list[str], width: float = 595.3, height: float = 841.9):
    from docx import Document
    from docx.shared import Pt

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Pt(width), Pt(height)
    section.left_margin = section.right_margin = Pt(36)
    section.top_margin = section.bottom_margin = Pt(36)
    style = document.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(6)
    for text in paragraphs:
        document.add_paragraph(text)
    return document


def append_document(composer, document):
    from docx.enum.section import WD_SECTION_START

    # docxcompose переносит изображения, связи и стили. Явная граница разделов
    # сохраняет размеры страниц и не склеивает соседние сканы в одну страницу.
    previous = deepcopy(composer.doc.element.body.sectPr)
    paragraph = composer.doc.add_paragraph()
    paragraph._p.get_or_add_pPr().append(previous)
    composer.append(document)
    body = composer.doc.element.body
    body.remove(body.sectPr)
    body.append(deepcopy(document.element.body.sectPr))
    composer.doc.sections[-1].start_type = WD_SECTION_START.NEW_PAGE


def digital_document(pdf, start: int, end: int):
    from docx import Document

    from infrastructure.workers.pdf_word import convert_document

    result = io.BytesIO()
    convert_document(pdf, result, start, end)
    result.seek(0)
    return Document(result)


def save_result(texts, documents, output, target, recognized, language):
    if not any(text.strip() for text in texts):
        raise OcrError(
            "OCR не нашёл читаемый текст. Попробуйте более чёткий скан и проверьте выбранный язык.",
            code="ocr_text_missing",
        )
    if target == "txt":
        output.write_text("\n\n\f\n\n".join(texts), encoding="utf-8")
    else:
        from docxcompose.composer import Composer

        composer = Composer(documents[0])
        for document in documents[1:]:
            append_document(composer, document)
        composer.save(output)
    return {"pages": len(texts), "recognized_pages": recognized, "language": language}


def process_pdf(pdf, analysis, output, target, language, profile="quality"):
    if profile == "fast":
        warn(
            "Быстрый OCR: снижено разрешение, поворот автоматически не определяется. "
            "Для мелкого текста и повёрнутых страниц выберите точный режим.",
            code="warning_fast_ocr",
        )
    recognizer = None
    previous_directory = os.getcwd()
    documents, texts = [], []
    recognized = 0
    try:
        index = 0
        while index < len(pdf):
            report(
                index / len(pdf),
                f"OCR · страница {index + 1}/{len(pdf)}",
                code="progress_ocr_page",
                parameters={"page": index + 1, "total": len(pdf)},
            )
            page = pdf[index]
            if not analysis.scans[index]:
                start = index
                while index < len(pdf) and not analysis.scans[index]:
                    texts.append(analysis.texts[index])
                    index += 1
                if target == "docx":
                    documents.append(digital_document(pdf, start, index - 1))
                report(
                    index / len(pdf),
                    f"Восстановлено страниц: {index}/{len(pdf)}",
                    code="progress_pdf_restored",
                    parameters={"page": index, "total": len(pdf)},
                )
                continue
            if recognizer is None:
                recognizer = Recognizer(language, profile)
            area = page.rect.width * page.rect.height
            if area <= 0:
                raise OcrError("Некорректный размер страницы PDF.", code="ocr_pdf_page_invalid")
            scale = min(recognizer.dpi / 72, math.sqrt(MAX_PIXELS / area) * 0.99)
            if scale < 1:
                raise OcrError("Страница PDF слишком большая для OCR.", code="ocr_pdf_page_limit")
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            with pixmap.pil_image() as image:
                paragraphs = recognizer.paragraphs(image)
            del pixmap
            texts.append("\n\n".join(paragraphs))
            if target == "docx":
                documents.append(text_document(paragraphs, page.rect.width, page.rect.height))
            recognized += 1
            index += 1
            report(
                index / len(pdf),
                f"Распознано страниц: {index}/{len(pdf)}",
                code="progress_pdf_recognized",
                parameters={"page": index, "total": len(pdf)},
            )
        return save_result(texts, documents, output, target, recognized, language)
    finally:
        if recognizer is not None:
            recognizer.close()
        os.chdir(previous_directory)


def process(
    source: Path, output: Path, target: str, language: str, mode: str, profile="quality", rotation=0
) -> dict:
    from infrastructure.engines.converters.input_rotation import rotate_frames

    rotation = int(rotation)
    if (
        target not in ("txt", "docx")
        or language not in ("rus", "eng", "rus+eng")
        or mode not in ("auto", "always", "off")
        or profile not in ("quality", "fast")
        or rotation not in (0, 90, 180, 270)
    ):
        raise OcrError("Недопустимый формат, язык или режим OCR.", code="ocr_options_invalid")
    if profile == "fast":
        warn(
            "Быстрый OCR: снижено разрешение, поворот автоматически не определяется. "
            "Для мелкого текста и повёрнутых страниц выберите точный режим.",
            code="warning_fast_ocr",
        )
    if source.suffix.lower() == ".pdf":
        from infrastructure.engines.pdf_text import analyze

        with pymupdf.open(source) as pdf:
            analysis = analyze(pdf, mode == "always")
            if mode == "off":
                analysis.scans = [False] * len(pdf)
            return process_pdf(pdf, analysis, output, target, language, profile)
    previous_directory = os.getcwd()
    recognizer = None
    frames = []
    try:
        frames = rotate_frames(load_frames(source, all_frames=True), rotation)
        recognizer = Recognizer(language, profile)
        documents, texts = [], []
        for index, frame in enumerate(frames):
            report(
                index / len(frames),
                f"OCR · изображение {index + 1}/{len(frames)}",
                code="progress_ocr_image",
                parameters={"page": index + 1, "total": len(frames)},
            )
            paragraphs = recognizer.paragraphs(frame)
            texts.append("\n\n".join(paragraphs))
            if target == "docx":
                landscape = frame.width > frame.height
                documents.append(
                    text_document(paragraphs, 841.9 if landscape else 595.3, 595.3 if landscape else 841.9)
                )
            report(
                (index + 1) / len(frames),
                f"Распознано изображений: {index + 1}/{len(frames)}",
                code="progress_images_recognized",
                parameters={"page": index + 1, "total": len(frames)},
            )
        return save_result(texts, documents, output, target, len(frames), language)
    finally:
        for frame in frames:
            frame.close()
        if recognizer is not None:
            recognizer.close()
        os.chdir(previous_directory)


def main(
    source: str, output: str, target: str, language: str, mode: str, profile="quality", rotation=0
) -> int:
    destination = Path(output)
    status = destination.with_suffix(destination.suffix + ".ocr.json")
    try:
        result = process(Path(source), destination, target, language, mode, profile, rotation)
    except Exception as exc:
        logger.exception("OCR worker failed")
        result = {
            "error": str(exc) if isinstance(exc, OcrError) else "OCR не смог обработать файл. Проверьте скан."
        }
        if isinstance(exc, OcrError):
            if exc.error_info is not None:
                result["error_info"] = exc.error_info
        else:
            result["error_info"] = {"code": "ocr_scan_failed", "parameters": {}}
    status.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 1 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
