"""Exercise managed colors and EXIF through the actual frozen converter."""

import io
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/backend"))
sys.path.insert(0, str(ROOT))
from app.converters import worker
from app.models import Options

from tests.test_photo_settings import photo


def main():
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="photo-frozen-") as temporary:
        root = Path(temporary)
        os.environ["FORMA_STORAGE_DIR"] = str(root / "profile")
        data, _ = photo()
        source = root / "photo.jpg"
        source.write_bytes(data)
        sys.frozen = True
        sys.executable = str(ROOT / "release/desktop/Forma/Forma.exe")
        out = root / "metadata"
        out.mkdir()
        paths = worker.convert(
            source,
            out / "output.png",
            "png",
            Options(color_profile="srgb", photo_metadata="no_gps", max_side=16),
            lambda _: None,
        )
        with Image.open(paths[0]) as image:
            assert (
                image.size == (8, 16)
                and 34853 not in image.getexif()
                and 271 in image.getexif()
            )
            assert (
                ImageCms.ImageCmsProfile(
                    io.BytesIO(image.info["icc_profile"])
                ).profile.xcolor_space.strip()
                == "RGB"
            )
        transparent = root / "transparent.png"
        Image.new("RGBA", (40, 40), (255, 0, 0, 0)).save(transparent)
        out = root / "background"
        out.mkdir()
        paths = worker.convert(
            transparent,
            out / "output.jpg",
            "jpg",
            Options(photo_background="#224466", quality=100),
            lambda _: None,
        )
        with Image.open(paths[0]) as image:
            assert all(
                abs(a - b) <= 2 for a, b in zip(image.getpixel((20, 20)), (34, 68, 102))
            )
        print(
            "Frozen photo settings passed: LittleCMS sRGB, EXIF/GPS, orientation/resize and selected background"
        )


if __name__ == "__main__":
    main()
