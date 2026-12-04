import base64
import io
from types import SimpleNamespace

import pytest
import rawpy
from PIL import Image

from app import preview
from app.errors import ConversionError


class EmbeddedRaw:
    sizes = SimpleNamespace(width=4000, height=3000, flip=6)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def open_buffer(self, stream):
        assert stream.read() == b"test raw"

    def unpack(self):
        pytest.fail("Preview must not unpack RAW sensor data")

    def postprocess(self, **kwargs):
        pytest.fail("Preview must not develop RAW sensor data")

    def extract_thumb(self):
        content = io.BytesIO()
        Image.new("RGB", (80, 60), "red").save(content, "JPEG")
        return SimpleNamespace(format=rawpy.ThumbFormat.JPEG, data=content.getvalue())


def test_embedded_raw_preview_preserves_original_dimensions_and_orientation(monkeypatch):
    monkeypatch.setattr(rawpy, "RawPy", EmbeddedRaw)
    data = preview.create(b"test raw", "nef")
    assert data["pages"][0]["width"] == 3000 and data["pages"][0]["height"] == 4000
    content = base64.b64decode(data["pages"][0]["image"].split(",")[1])
    with Image.open(io.BytesIO(content)) as image:
        assert image.size == (60, 80)
        assert image.getpixel((0, 0))[0] >= 250


def test_missing_raw_thumbnail_does_not_trigger_full_development(monkeypatch):
    class WithoutThumbnail(EmbeddedRaw):
        def extract_thumb(self):
            raise rawpy.LibRawNoThumbnailError()

    monkeypatch.setattr(rawpy, "RawPy", WithoutThumbnail)
    with pytest.raises(ConversionError, match="можно конвертировать без предпросмотра") as error:
        preview.create(b"test raw", "nef")
    assert error.value.error_info == {"code": "raw_thumbnail_missing", "parameters": {}}
