"""Скан с русским и английским печатным текстом, без скрытого текстового слоя."""

import io

from PIL import Image, ImageDraw, ImageFont


def scan_image() -> bytes:
    try:
        font = ImageFont.truetype("arial.ttf", 52)
    except OSError:
        font = ImageFont.truetype("DejaVuSans.ttf", 52)
    image = Image.new("RGB", (1700, 1000), "white")
    draw = ImageDraw.Draw(image)
    lines = [
        "Проверка распознавания", "Договор номер 12345", "Русский текст документа",
        "English document", "Total 67890", "Automatic text recognition",
    ]
    for index, text in enumerate(lines):
        draw.text((90, 100 + index * 115), text, font=font, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
