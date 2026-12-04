import io
import json
import zipfile

import pytest
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.dependencies import ffmpeg, libreoffice, ms_office
from tests.fixtures.jobs import result_bytes, submit


def text_pdf():
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 14 Tf 30 100 Td (Hello Forma) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("target", ["jpg", "png", "webp", "gif", "bmp", "tiff", "ico", "avif"])
def test_image_formats(client, png, target):
    job = submit(client, [("Фото.png", png)], target)
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as result:
        result.load()
        assert result.width > 0 and result.height > 0
        if target == "jpg":
            assert result.mode == "RGB"


def test_image_resize_limits_longest_side(client, png):
    job = submit(client, [("Фото.png", png)], "jpg", '{"max_side": 32}')
    assert job["status"] == "done", job
    with Image.open(io.BytesIO(result_bytes(client, job))) as result:
        assert max(result.size) == 32
    job = submit(client, [("Фото.png", png)], "png", '{"max_side": 500}')
    with Image.open(io.BytesIO(result_bytes(client, job))) as result:
        assert result.size == (96, 64)


def test_merge_images_and_pdf(client, png):
    job = submit(client, [("Фото.png", png), ("Страница.pdf", text_pdf())], "pdf", '{"merge": true}')
    assert job["status"] == "done", job
    result = PdfReader(io.BytesIO(result_bytes(client, job)))
    assert len(result.pages) == 2
    assert "Hello Forma" in result.pages[1].extract_text()
    folder = client.app.state.store.root / job["id"]
    assert (folder / "input").exists()  # Retained within quota for original/result comparison.
    assert job["input_retained"]
    assert not (folder / "work").exists()


@pytest.mark.parametrize("target", ["png", "jpg", "webp", "tiff", "txt", "docx"])
def test_pdf_exports(client, target):
    job = submit(client, [("Документ.pdf", text_pdf())], target)
    assert job["status"] == "done", job
    content = result_bytes(client, job)
    if target == "txt":
        assert "Hello Forma" in content.decode("utf-8")
    elif target == "docx":
        assert "Hello Forma" in " ".join(p.text for p in Document(io.BytesIO(content)).paragraphs)
        assert job["warnings"]
    else:
        with Image.open(io.BytesIO(content)) as image:
            assert image.width == 625  # 300 points × 150 DPI / 72


def test_pdf_without_text_reports_ocr(client, png):
    image_job = submit(client, [("Скан.png", png)], "pdf")
    job = submit(client, [("Скан.pdf", result_bytes(client, image_job))], "txt")
    assert job["status"] == "failed"
    assert "OCR" in job["error"]


def test_multiframe_tiff_becomes_multipage_pdf(client):
    buffer = io.BytesIO()
    first = Image.new("RGB", (50, 50), "red")
    first.save(buffer, "TIFF", save_all=True, append_images=[Image.new("RGB", (50, 50), "blue")])
    job = submit(client, [("Страницы.tiff", buffer.getvalue())], "pdf")
    assert len(PdfReader(io.BytesIO(result_bytes(client, job))).pages) == 2


def test_csv_xlsx_json_roundtrip(client):
    csv = 'Имя;Значение\nАнна;42\nТекст;"=1+1"\n'.encode("utf-8-sig")
    job = submit(client, [("Данные.csv", csv)], "xlsx")
    assert job["status"] == "done", job
    content = result_bytes(client, job)
    workbook = load_workbook(io.BytesIO(content))
    assert workbook.active["A2"].value == "Анна"
    assert workbook.active["B3"].value == "=1+1"
    assert workbook.active["B3"].data_type == "s"
    workbook.close()
    json_job = submit(client, [("Данные.xlsx", content)], "json")
    assert json.loads(result_bytes(client, json_job)) == [
        ["Имя", "Значение"],
        ["Анна", "42"],
        ["Текст", "=1+1"],
    ]


def test_zip_duplicate_names(client, png):
    job = submit(client, [("image.png", png), ("3 — image.png", png), ("image.png", png)], "jpg")
    assert job["status"] == "done", job
    response = client.get(f"/api/jobs/{job['id']}/download")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist())) == 3
        for name in archive.namelist():
            with Image.open(io.BytesIO(archive.read(name))) as image:
                assert image.format == "JPEG"


@pytest.mark.skipif(not (libreoffice() or ms_office("document")), reason="Нужен Word или LibreOffice")
def test_real_docx_to_pdf(client):
    document = Document()
    document.add_heading("Проверка конвертации", 0)
    document.add_paragraph("Привет, мир! Документ создан для проверки Forma.")
    buffer = io.BytesIO()
    document.save(buffer)
    job = submit(client, [("Проверка.docx", buffer.getvalue())], "pdf")
    assert job["status"] == "done", job
    pdf = PdfReader(io.BytesIO(result_bytes(client, job)))
    assert len(pdf.pages) >= 1
    assert "Привет" in "".join(page.extract_text() for page in pdf.pages)


@pytest.mark.skipif(not ffmpeg(), reason="Нужен FFmpeg")
@pytest.mark.parametrize("target", ["mp3", "wav", "flac", "aac", "ogg", "m4a", "opus", "aiff", "wma"])
def test_audio_conversions(client, tmp_path, target):
    from app.converters.process import run

    source = tmp_path / "tone.wav"
    run([ffmpeg(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.15", str(source)])
    job = submit(client, [("Звук.wav", source.read_bytes())], target)
    assert job["status"] == "done", job
    result = tmp_path / f"result.{target}"
    result.write_bytes(result_bytes(client, job))
    # Декодируем результат: проверяется содержимое, а не только наличие файла.
    run([ffmpeg(), "-v", "error", "-i", str(result), "-f", "null", "-"])


@pytest.mark.skipif(not ffmpeg(), reason="Нужен FFmpeg")
@pytest.mark.parametrize(
    "target", ["mp4", "mkv", "mov", "avi", "webm", "m4v", "wmv", "mpeg", "mpg", "3gp", "gif"]
)
def test_video_conversions(client, tmp_path, target):
    from app.converters.process import run

    source = tmp_path / "video.mp4"
    run(
        [
            ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=96x64:d=0.15:r=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.15",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            str(source),
        ]
    )
    job = submit(client, [("Видео.mp4", source.read_bytes())], target)
    assert job["status"] == "done", job
    result = tmp_path / f"result.{target}"
    result.write_bytes(result_bytes(client, job))
    run([ffmpeg(), "-v", "error", "-i", str(result), "-f", "null", "-"])
