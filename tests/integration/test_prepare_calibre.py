import io
import zipfile

import pytest

from tools.build.prepare_calibre import extract_engine


@pytest.mark.parametrize("prefix", ["", "Calibre Portable/"])
def test_portable_wrapper_is_normalized_without_changing_engine_contents(tmp_path, prefix):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(prefix + "Calibre/ebook-convert.exe", b"original binary")
        archive.writestr(prefix + "Calibre/app/resources/license.txt", b"upstream license")
        archive.writestr(prefix + "Calibre Portable.exe", b"unused launcher")
    with zipfile.ZipFile(buffer) as archive:
        extract_engine(archive, tmp_path)
    assert (tmp_path / "Calibre/ebook-convert.exe").read_bytes() == b"original binary"
    assert (tmp_path / "Calibre/app/resources/license.txt").read_bytes() == b"upstream license"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["Calibre"]


def test_engine_extraction_rejects_escape_from_its_own_directory(tmp_path):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Calibre Portable/Calibre/../../outside.txt", b"escape")
    with zipfile.ZipFile(buffer) as archive, pytest.raises(RuntimeError, match="Unsafe path"):
        extract_engine(archive, tmp_path / "engines")
    assert not (tmp_path / "outside.txt").exists()
