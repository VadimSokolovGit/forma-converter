"""CPU scan processing, imported only by the isolated scan worker."""

import base64
import io
import math

import cv2
import numpy as np
from domain.errors import ConversionError
from PIL import Image, ImageOps

from infrastructure.config import MAX_FILE_BYTES, MAX_PIXELS


def deskew_angle(gray):
    scale = min(1, 1400 / max(gray.shape))
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    _, ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Join nearby glyphs/words before looking for text baselines, not individual letter strokes.
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, max(15, small.shape[1] // 35)), np.uint8))
    edges = cv2.Canny(ink, 60, 160)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 720, threshold=40, minLineLength=max(30, small.shape[1] // 12), maxLineGap=15
    )
    samples = []
    if lines is not None:
        for x1, y1, x2, y2 in lines[:, 0]:
            angle = math.degrees(math.atan2(int(y2) - int(y1), int(x2) - int(x1)))
            angle = (angle + 90) % 180 - 90
            if abs(angle) <= 15:
                samples.append((angle, math.hypot(int(x2) - int(x1), int(y2) - int(y1))))
    if len(samples) < 4:
        return 0, False
    samples.sort()
    total = sum(weight for _, weight in samples)
    current = 0
    median = 0
    for angle, weight in samples:
        current += weight
        if current >= total / 2:
            median = angle
            break
    support = sum(weight for angle, weight in samples if abs(angle - median) < 2) / total
    return (round(median, 2), True) if support >= 0.7 else (0, False)


def process(content, settings):
    if not content or len(content) > MAX_FILE_BYTES:
        raise ConversionError("Для обработки скана выберите изображение до 100 МБ.", code="scan_bytes")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "n_frames", 1) != 1:
                raise ConversionError(
                    "Нужен одностраничный скан до 40 мегапикселей.", code="scan_frames_pixels"
                )
            with ImageOps.exif_transpose(image).convert("RGBA") as rgba:
                paper = Image.new("RGB", rgba.size, "white")
                paper.paste(rgba, mask=rgba.getchannel("A"))
                rgb = np.asarray(paper).copy()
                paper.close()
        notes = []
        note_info = []
        if settings.remove_shadows:
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            scale = min(1, 1200 / max(gray.shape))
            small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
            background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))
            background = cv2.GaussianBlur(background, (0, 0), 15)
            background = cv2.resize(background, (rgb.shape[1], rgb.shape[0]))
            background = np.maximum(background, 32)
            for channel in range(3):
                rgb[:, :, channel] = cv2.divide(rgb[:, :, channel], background, scale=245)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        angle = settings.angle
        if settings.auto_deskew:
            angle, confident = deskew_angle(gray)
            if not confident:
                notes.append("Наклон не определён надёжно. При необходимости задайте угол вручную.")
                note_info.append({"code": "scan_angle_uncertain", "parameters": {}})
        if abs(angle) >= 0.05:
            height, width = gray.shape
            matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
            cosine, sine = abs(matrix[0, 0]), abs(matrix[0, 1])
            new_width = math.ceil(height * sine + width * cosine)
            new_height = math.ceil(height * cosine + width * sine)
            if new_width * new_height > MAX_PIXELS:
                raise ConversionError(
                    "После выравнивания получится более 40 Мп. Сначала уменьшите скан.",
                    code="scan_rotated_pixels",
                )
            matrix[0, 2] += (new_width - width) / 2
            matrix[1, 2] += (new_height - height) / 2
            rgb = cv2.warpAffine(
                rgb,
                matrix,
                (new_width, new_height),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=(255, 255, 255),
            )
        if settings.crop_margins:
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            mask = (gray < 210).astype(np.uint8)
            count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            # Keep punctuation and small marks while discarding isolated scanning noise.
            keep = np.zeros(count, np.uint8)
            keep[1:] = (stats[1:, cv2.CC_STAT_AREA] >= 3).astype(np.uint8)
            points = cv2.findNonZero(keep[labels])
            if points is not None:
                x, y, width, height = cv2.boundingRect(points)
                pad = max(12, round(min(gray.shape) * 0.02))
                rgb = rgb[
                    max(0, y - pad) : min(gray.shape[0], y + height + pad),
                    max(0, x - pad) : min(gray.shape[1], x + width + pad),
                ].copy()
            else:
                notes.append("Область с текстом не найдена: поля не обрезаны.")
                note_info.append({"code": "scan_text_not_found", "parameters": {}})
        if settings.contrast:
            lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
            lab[:, :, 0] = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8)).apply(lab[:, :, 0])
            rgb = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        if settings.mode != "color":
            rgb = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            if settings.mode == "bw":
                rgb = cv2.adaptiveThreshold(
                    rgb, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 51, 15
                )
        output = io.BytesIO()
        with Image.fromarray(rgb) as result_image:
            result_image.save(output, "PNG")
        if output.tell() > MAX_FILE_BYTES:
            raise ConversionError(
                "Результат больше 100 МБ. Сначала уменьшите скан.", code="scan_result_bytes"
            )
        return {
            "image": "data:image/png;base64," + base64.b64encode(output.getvalue()).decode(),
            "width": rgb.shape[1],
            "height": rgb.shape[0],
            "angle": angle,
            "notes": notes,
            "note_info": note_info,
        }
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(
            "Не удалось обработать скан. Проверьте изображение.", code="scan_failed"
        ) from exc
