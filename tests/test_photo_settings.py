import io
import json

import pytest
from PIL import Image, ImageCms, ImageOps
from PIL.TiffImagePlugin import IFDRational

from tests.conftest import result_bytes, submit


def photo():
    image = Image.new("RGB", (64, 32), (80, 140, 200))
    exif = Image.Exif()
    exif[271] = "Example camera"
    exif[274] = 6
    exif[34665] = {
        36867: "2026:10:28 12:00:00",
        40962: 64,
        40963: 32,
        37500: b"private vendor data",
    }
    exif[34853] = {
        1: "N",
        2: (IFDRational(55), IFDRational(0), IFDRational(0)),
        3: "E",
        4: (IFDRational(37), IFDRational(0), IFDRational(0)),
    }
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=95, icc_profile=profile, exif=exif)
    return buffer.getvalue(), profile


@pytest.mark.parametrize(
    "policy,gps,make",
    [("preserve", True, True), ("no_gps", False, True), ("remove", False, False)],
)
@pytest.mark.parametrize("target", ["png", "jpg", "webp", "tiff", "avif"])
def test_metadata_policy_and_orientation(client, policy, gps, make, target):
    source, icc = photo()
    job = submit(
        client, [("photo.jpg", source)], "png", json.dumps({"photo_metadata": policy})
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as output:
        assert output.size == (32, 64)
        assert output.info.get("icc_profile") == icc
        assert (34853 in output.getexif()) == gps
        assert (271 in output.getexif()) == make
        assert 274 not in output.getexif()
        assert ImageOps.exif_transpose(output).size == output.size
        if make:
            assert 37500 not in output.getexif().get_ifd(34665)


def test_remove_profile_and_resize_exif(client):
    source, _ = photo()
    job = submit(
        client,
        [("photo.jpg", source)],
        "png",
        json.dumps({"color_profile": "remove", "max_side": 16}),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as output:
        assert not output.info.get("icc_profile")
        assert output.size == (8, 16)
        exif = output.getexif().get_ifd(34665)
        assert exif[40962] == 8 and exif[40963] == 16


def test_background_is_user_color(client):
    source = io.BytesIO()
    Image.new("RGBA", (40, 40), (200, 50, 0, 0)).save(source, "PNG")
    job = submit(
        client,
        [("transparent.png", source.getvalue())],
        "jpg",
        json.dumps({"photo_background": "#224466", "quality": 100}),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as output:
        assert all(
            abs(a - b) <= 2 for a, b in zip(output.getpixel((20, 20)), (34, 68, 102))
        )


def test_lab_to_srgb_changes_pixels_not_only_tag(client):
    source = io.BytesIO()
    Image.new("LAB", (16, 16), (128, 128, 128)).save(
        source,
        "TIFF",
        icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes(),
    )
    job = submit(
        client,
        [("lab.tiff", source.getvalue())],
        "png",
        json.dumps({"color_profile": "srgb", "photo_metadata": "remove"}),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as output:
        assert output.mode == "RGB"
        r, g, b = output.getpixel((8, 8))
        assert 115 <= r <= 125 and abs(r - g) < 2 and abs(r - b) < 2
        assert (
            ImageCms.ImageCmsProfile(
                io.BytesIO(output.info["icc_profile"])
            ).profile.xcolor_space.strip()
            == "RGB"
        )


def test_invalid_background_rejected(client):
    source, _ = photo()
    response = client.post(
        "/api/jobs",
        files=[("files", ("photo.jpg", source))],
        data={
            "target": "png",
            "options": json.dumps({"photo_background": "url(invalid)"}),
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("mode", ["L", "LA", "P"])
def test_untagged_srgb_has_matching_rgb_channels(client, mode):
    image = Image.new(
        mode, (12, 12), (80, 128) if mode == "LA" else 80 if mode == "L" else 0
    )
    if mode == "P":
        image.putpalette([255, 0, 0] + [0, 0, 0] * 255)
        image.info["transparency"] = 0
    content = io.BytesIO()
    image.save(content, "PNG")
    job = submit(
        client,
        [("input.png", content.getvalue())],
        "png",
        json.dumps({"color_profile": "srgb"}),
    )
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as output:
        assert output.mode in ("RGB", "RGBA")
        assert (
            ImageCms.ImageCmsProfile(
                io.BytesIO(output.info["icc_profile"])
            ).profile.xcolor_space.strip()
            == "RGB"
        )
        if mode == "P":
            assert output.getpixel((0, 0))[3] == 0
        if mode == "LA":
            assert output.getpixel((0, 0)) == (80, 80, 80, 128)


def test_corrupt_icc_can_be_explicitly_removed(client):
    content = io.BytesIO()
    Image.new("RGB", (16, 16), "red").save(content, "JPEG", icc_profile=b"broken ICC")
    broken = submit(client, [("bad.jpg", content.getvalue())], "png")
    assert broken["status"] == "failed" and "ICC" in broken["error"]
    repaired = submit(
        client,
        [("bad.jpg", content.getvalue())],
        "png",
        json.dumps({"color_profile": "remove"}),
    )
    assert repaired["status"] == "done", repaired
    with Image.open(io.BytesIO(result_bytes(client, repaired))) as output:
        assert not output.info.get("icc_profile")
