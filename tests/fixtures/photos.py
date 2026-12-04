import io

from PIL import Image, ImageCms
from PIL.TiffImagePlugin import IFDRational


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
