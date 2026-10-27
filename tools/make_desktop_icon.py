"""Windows ICO из геометрии существующего логотипа Forma, без новых сервисов."""

from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent.parent
canvas = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(canvas)
mask = Image.new("L", (256, 256))
ImageDraw.Draw(mask).rounded_rectangle((0, 0, 255, 255), radius=64, fill=255)
for y in range(256):
    ratio = y / 255
    color = tuple(round(a + (b - a) * ratio) for a, b in zip((91, 91, 240), (139, 92, 246), strict=True))
    draw.line((0, y, 255, y), fill=(*color, 255))
canvas.putalpha(mask)
draw.rounded_rectangle((72, 60, 112, 196), radius=20, fill="white")
draw.rounded_rectangle((72, 60, 188, 100), radius=20, fill="white")
draw.rounded_rectangle((72, 112, 156, 148), radius=18, fill=(255, 255, 255, 215))
draw.ellipse((168, 168, 200, 200), fill=(255, 255, 255, 230))
destination = root / "src" / "frontend" / "assets" / "forma.ico"
canvas.save(destination, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(destination)
