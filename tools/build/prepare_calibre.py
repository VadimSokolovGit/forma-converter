"""Готовит неизменённый Calibre Portable, не запуская его мастер установки.

Подписанный upstream-пакет проверен при выборе версии; SHA-256 закреплён ниже.
Его PE-ресурс EXTRA содержит lzip с ZIP (см. upstream portable-installer.cpp).
"""

import hashlib
import lzma
import shutil
import struct
import urllib.request
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "9.17.0"
SHA256 = "a8477b961ef3b01e256d00133732297b49c42a3c5543e9345dffd7c147a82a91"


def prepare_sources():
    folder = ROOT / "src/backend/resources/sources"
    folder.mkdir(parents=True, exist_ok=True)
    sources = [
        (
            "calibre-9.17.0.tar.xz",
            "https://github.com/kovidgoyal/calibre/releases/download/v9.17.0/calibre-9.17.0.tar.xz",
            "07507ea8ace5f8a0f768c13afdb799ad685a636c1cdbd8b11162ddb419743be5",
        ),
        (
            "pandoc-3.9.tar.gz",
            "https://github.com/jgm/pandoc/archive/refs/tags/3.9.tar.gz",
            "d8da16e1ad1f685123fbc1a5a83b74766bcfd939dc6989484822f023bb70438f",
        ),
    ]
    for filename, url, digest in sources:
        path = folder / filename
        if not path.is_file():
            urllib.request.urlretrieve(url, path)
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise RuntimeError(f"Source archive SHA-256 mismatch: {filename}")


def prepare():
    destination = ROOT / "storage/engines"
    if (destination / "Calibre/ebook-convert.exe").is_file():
        print("Calibre Portable is ready")
        return
    package = ROOT / f"storage/toolchains/calibre-portable-installer-{VERSION}.exe"
    package.parent.mkdir(parents=True, exist_ok=True)
    if not package.is_file():
        urllib.request.urlretrieve(
            f"https://github.com/kovidgoyal/calibre/releases/download/v{VERSION}/{package.name}", package
        )
    with package.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise RuntimeError("Calibre package SHA-256 mismatch")
    import pefile

    pe = pefile.PE(str(package), fast_load=True)
    pe.parse_data_directories(directories=[2])
    entry = next(e for e in pe.DIRECTORY_ENTRY_RESOURCE.entries if str(e.name) == "EXTRA")
    location = entry.directory.entries[0].directory.entries[0].data.struct
    payload = pe.get_data(location.OffsetToData, location.Size)
    pe.close()
    if payload[:5] != b"LZIP\x00":
        raise RuntimeError("Unexpected Calibre portable payload format")
    size_code = payload[5]
    dictionary = (1 << (size_code & 31)) - ((1 << (size_code & 31)) // 16) * (size_code >> 5)
    decoder = lzma.LZMADecompressor(
        format=lzma.FORMAT_RAW,
        filters=[{"id": lzma.FILTER_LZMA1, "dict_size": dictionary, "lc": 3, "lp": 0, "pb": 2}],
    )
    expected_crc, expected_size = struct.unpack("<IQ", payload[-12:])
    temporary = package.with_suffix(".zip")
    count, crc = 0, 0
    with temporary.open("wb") as stream:
        for offset in range(6, len(payload) - 12, 1024 * 1024):
            data = decoder.decompress(payload[offset : min(offset + 1024 * 1024, len(payload) - 12)])
            count += len(data)
            if count > 1500 * 1024 * 1024:
                raise RuntimeError("Unexpected Calibre payload size")
            crc = zlib.crc32(data, crc)
            stream.write(data)
    if count != expected_size or crc != expected_crc or not decoder.eof:
        raise RuntimeError("Calibre payload CRC/size mismatch")
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(temporary) as archive:
        extract_engine(archive, destination)
    temporary.unlink()
    if not (destination / "Calibre/ebook-convert.exe").is_file():
        raise RuntimeError("Calibre binary missing after extraction")
    print("Calibre Portable prepared")


def extract_engine(archive, destination):
    """Keep the upstream engine intact, without its outer portable launcher folder."""
    engine = (destination / "Calibre").resolve()
    for entry in archive.infolist():
        name = entry.filename.replace("\\", "/").removeprefix("Calibre Portable/")
        if not name.startswith("Calibre/"):
            continue
        target = (destination / name).resolve()
        if not target.is_relative_to(engine):
            raise RuntimeError("Unsafe path in Calibre package")
        if entry.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


if __name__ == "__main__":
    prepare_sources()
    prepare()
