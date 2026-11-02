"""Детерминированный PDF с таблицей, изображением и двумя размерами страниц."""

import io

import pymupdf
from PIL import Image, ImageDraw


def layout_pdf() -> bytes:
    image = Image.new("RGB", (280, 120), "#dfe9f2")
    drawing = ImageDraw.Draw(image)
    drawing.rectangle((20, 25, 115, 100), fill="#2b6b9b")
    drawing.ellipse((150, 20, 250, 110), fill="#dc9438")
    image_bytes = io.BytesIO()
    image.save(image_bytes, "PNG")
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=595, height=842)
        page.insert_text((48, 70), "Forma layout test", fontname="hebo", fontsize=22, color=(0.1, 0.2, 0.3))
        page.insert_text((48, 105), "Editable text, an image and a real table.", fontsize=12)
        page.insert_image(pymupdf.Rect(48, 130, 328, 250), stream=image_bytes.getvalue())
        columns = [48, 300, 430, 547]
        rows = [300, 335, 370, 405]
        for x in columns:
            page.draw_line((x, rows[0]), (x, rows[-1]), width=0.8)
        for y in rows:
            page.draw_line((columns[0], y), (columns[-1], y), width=0.8)
        values = [["Product", "Count", "Total"], ["Conversion", "2", "120"], ["Support", "1", "60"]]
        for row, cells in enumerate(values):
            for column, text in enumerate(cells):
                page.insert_text(
                    (columns[column] + 10, rows[row] + 23), text,
                    fontsize=11, fontname="hebo" if row == 0 else "helv",
                )
        page.insert_text((48, 455), "The table cells must remain editable in Word.", fontsize=12)
        page = pdf.new_page(width=842, height=595)
        page.insert_text((48, 65), "Landscape page", fontname="hebo", fontsize=20)
        page.insert_text((48, 100), "Second page preserves its size and content.", fontsize=12)
        return pdf.tobytes()
