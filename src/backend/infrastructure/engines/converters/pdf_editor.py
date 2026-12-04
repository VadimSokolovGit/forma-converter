"""Non-destructive PDF page editing and invisible OCR over original page artwork."""

import io
import os

from domain.errors import ConversionError
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject

from infrastructure.config import MAX_PIXELS
from infrastructure.engines.converters.pdf import reader
from infrastructure.processes.execution import check_cancelled, report, warn


def searchable(writer, language):
    import pymupdf

    from infrastructure.engines.ocr_resources import available, tessdata_dir

    if not available():
        raise ConversionError(
            "Для поискового PDF установите компонент OCR с русским и английским языками.",
            code="pdf_searchable_ocr_missing",
        )
    models = tessdata_dir().resolve()
    content = io.BytesIO()
    writer.write(content)
    document = pymupdf.open(stream=content.getvalue(), filetype="pdf")
    previous = os.getcwd()
    try:
        # Isolated worker only. Relative model paths support Cyrillic Windows paths.
        os.chdir(models)
        for index, page in enumerate(document):
            check_cancelled()
            report(
                index / len(document),
                f"OCR: страница {index + 1}/{len(document)}",
                code="progress_pdf_ocr_page",
                parameters={"page": index + 1, "total": len(document)},
            )
            if page.get_text().strip():
                continue
            page.set_rotation(0)
            if page.rect.width * page.rect.height * (300 / 72) ** 2 > MAX_PIXELS:
                raise ConversionError(
                    "Страница слишком большая для OCR при 300 DPI.", code="pdf_searchable_pixels"
                )
            pixmap = page.get_pixmap(dpi=300, alpha=False, colorspace=pymupdf.csRGB)
            layer_reader = PdfReader(io.BytesIO(pixmap.pdfocr_tobytes(language=language, tessdata=".")))
            layer_writer = PdfWriter()
            layer_writer.append(layer_reader)
            layer_writer.remove_images()
            layer = layer_writer.pages[0]
            original = writer.pages[index]
            sx = float(original.cropbox.width) / float(layer.mediabox.width)
            sy = float(original.cropbox.height) / float(layer.mediabox.height)
            original.merge_transformed_page(
                layer,
                Transformation()
                .scale(sx, sy)
                .translate(float(original.cropbox.left), float(original.cropbox.bottom)),
            )
    finally:
        document.close()
        os.chdir(previous)
    warn(
        "Поисковый слой создан для страниц без текста. Проверьте распознавание имён и чисел.",
        code="warning_pdf_searchable",
    )


def crop_page(page, crop):
    # Preview honours /Rotate. Convert the top-left displayed rectangle back to
    # the existing CropBox without rasterizing or changing the page content.
    x, y, width, height = crop.x, crop.y, crop.width, crop.height
    rotation = page.rotation % 360
    if rotation == 90:
        x, y, width, height = y, 1 - x - width, height, width
    elif rotation == 180:
        x, y = 1 - x - width, 1 - y - height
    elif rotation == 270:
        x, y, width, height = 1 - y - height, x, height, width
    box = page.cropbox
    left, bottom, right, top = map(float, box)
    w, h = right - left, top - bottom
    page.cropbox = RectangleObject((
        left + max(0, x) * w, top - min(1, y + height) * h,
        left + min(1, x + width) * w, top - max(0, y) * h,
    ))


def convert(source, output, target, options):
    pdf = reader(source)
    pages = options.pdf_pages
    if pages is None:
        from domain.models import PdfPageEdit

        pages = [PdfPageEdit(index=index) for index in range(len(pdf.pages))]
    if not pages:
        raise ConversionError("Оставьте хотя бы одну страницу.", code="pdf_pages_empty")
    if len({page.index for page in pages}) != len(pages) or any(
        page.index >= len(pdf.pages) for page in pages
    ):
        raise ConversionError(
            "Список страниц не соответствует документу. Загрузите PDF заново.", code="pdf_page_list_invalid"
        )
    writer = PdfWriter()
    try:
        for position, edit in enumerate(pages):
            check_cancelled()
            report(
                position / len(pages),
                f"Подготавливаем страницу {position + 1}/{len(pages)}",
                code="progress_pdf_prepare_page",
                parameters={"page": position + 1, "total": len(pages)},
            )
            writer.append(pdf, pages=[edit.index], import_outline=False)
            if edit.crop is not None:
                crop_page(writer.pages[-1], edit.crop)
            writer.pages[-1].rotate(edit.rotation)
        if options.pdf_searchable:
            searchable(writer, options.ocr_language)
        outputs = []
        if options.pdf_split:
            for index, page in enumerate(writer.pages):
                check_cancelled()
                path = output.with_name(f"{output.stem} — {index + 1:03d}.pdf")
                with PdfWriter() as single:
                    single.add_page(page)
                    single.write(path)
                outputs.append(path)
        else:
            writer.write(output)
            outputs.append(output)
        warn(
            "Сохранена новая копия PDF. Редактирование может нарушить "
            "цифровые подписи и межстраничные ссылки.",
            code="warning_pdf_edit",
        )
        return outputs
    finally:
        writer.close()
