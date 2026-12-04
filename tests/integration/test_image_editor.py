import base64
import io

import pytest
from forma_desktop.inputs import InputService
from PIL import Image

from app.errors import ConversionError
from app.image_editor import source
from app.jobs import JobStore


def png(size=(100, 60)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, (25, 80, 130, 100)).save(buffer, "PNG")
    return buffer.getvalue()


def test_original_resolution_and_transparency():
    result = source(png((1800, 1200)), "png")
    assert (result["width"], result["height"]) == (1800, 1200)
    with Image.open(
        io.BytesIO(base64.b64decode(result["image"].split(",")[1]))
    ) as image:
        assert image.getpixel((0, 0)) == (25, 80, 130, 100)


def test_rejects_documents_and_corrupt_images():
    for content, extension in [(b"%PDF", "pdf"), (b"bad", "png")]:
        with pytest.raises(ConversionError):
            source(content, extension)


@pytest.fixture
def store(tmp_path):
    value = JobStore(tmp_path / "jobs")
    try:
        yield value
    finally:
        value.close()


def test_native_edited_copy_is_granted_and_original_is_untouched(tmp_path, store):
    original = tmp_path / "photo.png"
    original.write_bytes(png())
    service = InputService(store)
    selected = service.register([str(original)])["files"][0]
    before = original.read_bytes()
    result = service.editor_save(
        selected["nativeId"], source(png((40, 30)), "png")["image"]
    )
    assert result["nativeId"] != selected["nativeId"]
    assert result["name"] == "photo-edited.png"
    assert service.editor_source(result["nativeId"])["width"] == 40
    assert original.read_bytes() == before
    with pytest.raises(ConversionError):
        service.editor_source("ungranted-path")
    with pytest.raises(ConversionError):
        service.editor_save(selected["nativeId"], "data:image/png;base64,!!!")
