import io
import tarfile
import zipfile

import pytest
from docx import Document
from PIL import Image
from pypdf import PdfReader

from app.converters import archives
from app.converters.markup import clean_html
from app.formats import engine_for
from tests.fixtures.jobs import result_bytes, submit

SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
    b'<rect width="120" height="80" fill="red"/></svg>'
)
MD = "# Проверка книги\n\nРусский текст и English 123.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n"


@pytest.mark.parametrize("target", ["png", "jpg", "pdf"])
def test_svg_rendering(client, target):
    job = submit(client, [("Рисунок.svg", SVG)], target)
    assert job["status"] == "done", job
    data = result_bytes(client, job)
    if target == "pdf":
        assert len(PdfReader(io.BytesIO(data)).pages) == 1
    else:
        with Image.open(io.BytesIO(data)) as image:
            assert image.size == (120, 80)
            assert image.convert("RGB").getpixel((20, 20))[0] >= 250
    assert client.post("/api/preview", files={"file": ("Рисунок.svg", SVG)}).status_code == 200


@pytest.mark.parametrize(
    "svg",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///C:/secret.png"/></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" width="90000" height="90000"/>',
        b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg>&x;</svg>',
    ],
)
def test_svg_rejects_resources_and_bombs(client, svg):
    assert client.post("/api/preview", files={"file": ("x.svg", svg)}).status_code == 400
    assert submit(client, [("x.svg", svg)], "png")["status"] == "failed"


def sample_zip():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Папка/Текст.txt", "Точное содержимое 123".encode())
        archive.writestr("empty/", b"")
        archive.writestr("binary.bin", bytes(range(256)))
    return output.getvalue()


@pytest.mark.parametrize("middle", ["7z", "tar", "tgz", "gz", "bz2", "xz"])
def test_archive_roundtrip_preserves_paths_and_bytes(client, middle):
    first = submit(client, [("Архив.zip", sample_zip())], middle)
    assert first["status"] == "done", first
    name = first["outputs"][0]["name"]
    second = submit(client, [(name, result_bytes(client, first))], "zip")
    assert second["status"] == "done", second
    with zipfile.ZipFile(io.BytesIO(result_bytes(client, second))) as archive:
        assert archive.read("Папка/Текст.txt").decode() == "Точное содержимое 123"
        assert archive.read("binary.bin") == bytes(range(256))
        assert "empty/" in archive.namelist()


@pytest.mark.parametrize(
    "name", ["../outside", "C:/secret", "folder/../../secret", "file.txt:stream", "CON.txt"]
)
def test_archive_rejects_unsafe_paths(tmp_path, name):
    source = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(name, b"content")
    with pytest.raises(Exception, match="небезопасный"):
        archives.unpack(source, tmp_path / "output")


def test_archive_symlink_and_expansion_budget(tmp_path, monkeypatch):
    source = tmp_path / "link.tar"
    with tarfile.open(source, "w") as archive:
        link = tarfile.TarInfo("link")
        link.type, link.linkname = tarfile.SYMTYPE, "../outside"
        archive.addfile(link)
    with pytest.raises(Exception, match="ссылки"):
        archives.unpack(source, tmp_path / "output")
    monkeypatch.setattr(archives, "MAX_EXPANDED", 10)
    source = tmp_path / "large.zip"
    source.write_bytes(sample_zip())
    with pytest.raises(Exception, match="слишком большой"):
        archives.unpack(source, tmp_path / "output")


@pytest.mark.parametrize("target", ["html", "txt", "docx", "pdf", "epub", "fb2"])
def test_markdown_outputs_preserve_text(client, target):
    job = submit(client, [("Документ.md", MD.encode())], target)
    assert job["status"] == "done", job
    content = result_bytes(client, job)
    if target == "pdf":
        text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(content)).pages)
    elif target == "docx":
        document = Document(io.BytesIO(content))
        text = " ".join(p.text for p in document.paragraphs)
        assert document.tables[0].cell(1, 1).text == "2"
    elif target in ("epub", "fb2"):
        back = submit(client, [(f"Книга.{target}", content)], "txt")
        assert back["status"] == "done", back
        text = result_bytes(client, back).decode()
    else:
        text = content.decode()
    assert "Русский текст" in text and "English 123" in text


def test_html_sanitizes_active_content_and_remote_resources(client):
    source = (
        '<h1>Заголовок</h1><script>alert(1)</script><img src="file:///C:/secret"><p onclick="x()">Текст</p>'
    )
    cleaned = clean_html(source)
    assert "<script" not in cleaned and "onclick" not in cleaned and "file:///" not in cleaned
    job = submit(client, [("Сайт.html", source.encode())], "md")
    assert job["status"] == "done", job
    assert "Заголовок" in result_bytes(client, job).decode()


def test_extended_catalog_and_raw_failure(client):
    catalog = client.get("/api/formats").json()
    assert {"ebooks", "archives"} <= {g["id"] for g in catalog["groups"]}
    assert engine_for("cr3", "jpg") == "images"
    assert not engine_for("jpg", "raw") and not engine_for("png", "svg")
    job = submit(client, [("Повреждённый.nef", b"invalid")], "jpg")
    assert job["status"] == "failed" and job["error_action"]


@pytest.mark.parametrize("kindle", ["mobi", "azw3"])
def test_kindle_roundtrip(client, kindle):
    from app.dependencies import calibre

    if not calibre():
        pytest.skip("Calibre не установлен в тестовом окружении")
    epub = submit(client, [("Книга.md", MD.encode())], "epub")
    book = submit(client, [("Книга.epub", result_bytes(client, epub))], kindle)
    assert book["status"] == "done", book
    back = submit(client, [(f"Книга.{kindle}", result_bytes(client, book))], "txt")
    assert back["status"] == "done", back
    assert "Русский текст" in result_bytes(client, back).decode()


def test_epub_roundtrip_preserves_embedded_image(client, png):
    import base64

    source = (
        '<h1>Книга</h1><p>Текст</p><img src="data:image/png;base64,' + base64.b64encode(png).decode() + '">'
    )
    book = submit(client, [("Книга.html", source.encode())], "epub")
    assert book["status"] == "done", book
    with zipfile.ZipFile(io.BytesIO(result_bytes(client, book))) as archive:
        assert any(n.endswith(".png") for n in archive.namelist())
    back = submit(client, [("Книга.epub", result_bytes(client, book))], "docx")
    assert back["status"] == "done", back
    assert len(Document(io.BytesIO(result_bytes(client, back))).inline_shapes) == 1
