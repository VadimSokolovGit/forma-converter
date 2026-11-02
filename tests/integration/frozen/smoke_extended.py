"""Проверка новых конвертеров именно из собранного Forma.exe."""

import io
import json
import sys
import time
import zipfile
from pathlib import Path

import httpx
from docx import Document
from PIL import Image
from pypdf import PdfReader


def run(runtime_file, raw_file):
    runtime = json.loads(runtime_file.read_text(encoding="utf-8"))
    assert runtime["frozen"]
    passed = []
    with httpx.Client(base_url=runtime["url"], timeout=60) as client:
        catalog = client.get("/api/formats").json()
        assert catalog["engines"]["markup"]["available"] and catalog["engines"]["ebooks"]["available"]

        def convert(name, data, target, options=None):
            response = client.post(
                "/api/jobs",
                files={"files": (name, data)},
                data={"target": target, "options": json.dumps(options or {})},
            )
            response.raise_for_status()
            identifier = response.json()["id"]
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{identifier}").json()
                if job["status"] in ("done", "failed"):
                    break
                time.sleep(0.1)
            assert job["status"] == "done", job
            result = client.get(f"/api/jobs/{identifier}/files/{job['outputs'][0]['id']}")
            result.raise_for_status()
            return result.content

        svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
            b'<rect width="120" height="80" fill="red"/></svg>'
        )
        image = convert("Рисунок.svg", svg, "png")
        with Image.open(io.BytesIO(image)) as decoded:
            assert decoded.size == (120, 80)
        client.post("/api/preview", files={"file": ("Рисунок.svg", svg)}).raise_for_status()
        passed.append("bundled resvg: SVG to PNG and preview")

        image = convert(raw_file.name, raw_file.read_bytes(), "jpg", {"max_side": 1280})
        with Image.open(io.BytesIO(image)) as decoded:
            assert max(decoded.size) == 1280
        passed.append("bundled LibRaw: real Nikon NEF to JPEG")

        source = io.BytesIO()
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("Папка/Текст.txt", "Точное содержимое".encode())
        seven = convert("Архив.zip", source.getvalue(), "7z")
        tar = convert("Архив.7z", seven, "gz")
        zipped = convert("Архив.tar.gz", tar, "zip")
        with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
            assert archive.read("Папка/Текст.txt").decode() == "Точное содержимое"
        passed.append("ZIP to 7Z to TAR.GZ to ZIP preserves paths and bytes")

        markdown = "# Проверка книги\n\nРусский текст и English 123.\n\n|A|B|\n|---|---|\n|1|2|\n".encode()
        document = Document(io.BytesIO(convert("Документ.md", markdown, "docx")))
        assert document.tables[0].cell(1, 1).text == "2"
        pdf = PdfReader(io.BytesIO(convert("Документ.md", markdown, "pdf")))
        assert "Русский текст" in "".join(p.extract_text() for p in pdf.pages)
        passed.append("bundled Pandoc and MuPDF: Markdown to Word and PDF with Cyrillic")
        epub = convert("Книга.md", markdown, "epub")
        fb2 = convert("Книга.epub", epub, "fb2")
        assert "Русский текст" in convert("Книга.fb2", fb2, "txt").decode()
        for target in ("mobi", "azw3"):
            book = convert("Книга.epub", epub, target)
            assert "Русский текст" in convert(f"Книга.{target}", book, "txt").decode()
        passed.append("EPUB/FB2 and bundled Calibre MOBI/AZW3 roundtrips preserve Russian text")
    report = {"frozen": True, "passed": passed}
    runtime_file.with_name("extended-smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
