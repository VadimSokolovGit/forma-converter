import threading
from pathlib import Path

import pypdfium2 as pdfium
from domain.errors import ConversionError
from domain.models import Options
from pypdf import PdfReader, PdfWriter

from infrastructure.config import MAX_PAGES, MAX_PIXELS
from infrastructure.engines.converters.images import save_image
from infrastructure.processes.execution import in_conversion_worker, report

# PDFium требует сериализации вызовов внутри одного процесса.
PDFIUM_LOCK = threading.Lock()


def reader(source: Path) -> PdfReader:
    document = PdfReader(source)
    if document.is_encrypted and not document.decrypt(""):
        raise ConversionError("PDF защищён паролем. Сначала сохраните копию без пароля.", code="pdf_password")
    if len(document.pages) > MAX_PAGES:
        raise ConversionError(
            f"В PDF больше {MAX_PAGES} страниц. Разделите документ на части.",
            code="pdf_pages_limit",
            parameters={"maximum": MAX_PAGES},
        )
    if not document.pages:
        raise ConversionError("В PDF нет страниц.", code="pdf_empty")
    return document


def convert(source: Path, output: Path, target: str, options: Options) -> list[Path]:
    if target in ("txt", "docx"):
        if not in_conversion_worker():
            from infrastructure.processes.conversion import convert as isolated

            return isolated(source, output, target, options, lambda value: None)
        from infrastructure.engines.pdf_text import convert as convert_text

        return convert_text(source, output, target, options)
    pdf = reader(source)
    if target == "pdf":
        with PdfWriter() as writer:
            writer.append(pdf)
            writer.write(output)
        return [output]
    outputs = []
    with PDFIUM_LOCK, pdfium.PdfDocument(source) as document:
        for index in range(len(document)):
            report(
                index / len(document),
                f"Страница {index + 1}/{len(document)}",
                code="progress_pdf_page",
                parameters={"page": index + 1, "total": len(document)},
            )
            page = document[index]
            try:
                width, height = page.get_size()
                if width * height * (options.dpi / 72) ** 2 > MAX_PIXELS:
                    raise ConversionError("Страница слишком большая. Уменьшите DPI.", code="pdf_page_pixels")
                bitmap = page.render(scale=options.dpi / 72)
                try:
                    image = bitmap.to_pil()
                    path = output.with_name(f"{output.stem} — {index + 1:03d}.{target}")
                    save_image(image, path, target, options)
                    image.close()
                    outputs.append(path)
                finally:
                    bitmap.close()
            finally:
                page.close()
            report(
                (index + 1) / len(document),
                f"Готово страниц: {index + 1}/{len(document)}",
                code="progress_pdf_pages_done",
                parameters={"page": index + 1, "total": len(document)},
            )
    return outputs


def merge(sources: list[Path], output: Path) -> Path:
    with PdfWriter() as writer:
        total = 0
        for source in sources:
            pdf = reader(source)
            total += len(pdf.pages)
            if total > MAX_PAGES:
                raise ConversionError(
                    f"В объединённом PDF допускается максимум {MAX_PAGES} страниц.",
                    code="pdf_merge_limit",
                    parameters={"maximum": MAX_PAGES},
                )
            writer.append(pdf)
        writer.write(output)
    return output
