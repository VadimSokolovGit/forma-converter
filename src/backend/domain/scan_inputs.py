"""Pure decoding and size rules for scan-editing requests."""

import base64
import binascii

from domain.errors import ConversionError
from domain.scan_settings import ScanSettings


def validate_scan_content(content, *, max_file_bytes):
    if not content or len(content) > max_file_bytes:
        raise ConversionError("Для обработки скана выберите изображение до 100 МБ.", code="scan_bytes")


def parse_data_url(data, settings, *, max_file_bytes):
    if (
        not isinstance(data, str)
        or not data.startswith("data:image/png;base64,")
        or len(data) > max_file_bytes * 4 // 3 + 100
    ):
        raise ConversionError("Некорректное изображение скана.", code="scan_invalid")
    try:
        content = base64.b64decode(data.split(",", 1)[1], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ConversionError("Некорректное изображение скана.", code="scan_invalid") from exc
    return content, ScanSettings.model_validate(settings)
