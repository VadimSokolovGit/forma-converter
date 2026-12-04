"""Verify PDF editing and OCR through the actual frozen worker."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))
from app.converters import worker  # noqa: E402
from app.models import Options, PdfPageEdit  # noqa: E402


def main():
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="pdf-editor-frozen-") as temporary:
        root = Path(temporary)
        os.environ["FORMA_STORAGE_DIR"] = str(root / "profile")
        source = root / "document.pdf"
        with PdfWriter() as writer:
            for n in range(3):
                writer.add_blank_page(width=200 + n * 10, height=300)
            writer.write(source)
        sys.frozen = True
        sys.executable = str(ROOT / "release/desktop/Forma/Forma.exe")
        out = root / "edited"
        out.mkdir()
        result = worker.convert(
            source,
            out / "edited.pdf",
            "pdf",
            Options(
                operation="pdfedit",
                pdf_pages=[PdfPageEdit(index=2, rotation=90), PdfPageEdit(index=0)],
            ),
            lambda _: None,
        )
        pdf = PdfReader(result[0])
        assert (
            len(pdf.pages) == 2 and pdf.pages[0].rotation == 90 and float(pdf.pages[0].mediabox.width) == 220
        )
        image = Image.new("RGB", (1200, 500), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 55)
        draw.text((70, 150), "Hello document 12345", font=font, fill="black")
        draw.text((70, 250), "Привет документ 67890", font=font, fill="black")
        scan = root / "scan.pdf"
        image.save(scan, "PDF", resolution=150)
        out = root / "ocr"
        out.mkdir()
        result = worker.convert(
            scan,
            out / "searchable.pdf",
            "pdf",
            Options(operation="pdfedit", pdf_searchable=True),
            lambda _: None,
        )
        with pymupdf.open(scan) as before, pymupdf.open(result[0]) as after:
            assert "Привет" in after[0].get_text() and after[0].search_for("12345")
            assert before[0].get_pixmap().samples == after[0].get_pixmap().samples
        print(
            "Frozen PDF editor passed: reorder, rotate, selection, Russian/English OCR, "
            "searchable text, exact artwork"
        )


if __name__ == "__main__":
    main()
