"""Pandoc читает разметку/книги; HTML в PDF верстает готовый PyMuPDF Story."""

import re

import pymupdf
from domain.errors import ConversionError
from lxml import html

from infrastructure.config import MAX_PAGES
from infrastructure.engines.capabilities import pandoc
from infrastructure.engines.converters.data import read_text
from infrastructure.processes.execution import report
from infrastructure.processes.runner import run

READERS = {"md": "gfm", "markdown": "gfm", "html": "html", "htm": "html", "txt": "plain"}
WRITERS = {"md": "gfm", "markdown": "gfm", "html": "html5", "htm": "html5", "txt": "plain"}


def clean_html(content):
    document = html.document_fromstring(content)
    for node in document.xpath("//script|//iframe|//object|//embed|//link|//form|//input|//button|//base"):
        node.drop_tree()
    for node in document.iter():
        for key, value in list(node.attrib.items()):
            if key.lower().startswith("on") or key.lower() in ("srcdoc", "http-equiv"):
                del node.attrib[key]
            elif key.lower() in ("src", "href", "poster", "background"):
                if not value.startswith(("#", "data:image/")):
                    del node.attrib[key]
            elif key.lower() == "style":
                node.attrib[key] = re.sub(r"url\([^)]*\)|@import[^;]*;?", "", value, flags=re.I)
        if node.tag == "style":
            node.text = re.sub(r"url\([^)]*\)|@import[^;]*;?", "", node.text or "", flags=re.I)
    return html.tostring(document, encoding="unicode", method="html")


def html_pdf(content, output):
    report(None, "Верстаем страницы PDF", code="progress_pdf_layout")
    page = pymupdf.Rect(0, 0, 595, 842)
    area = page + (36, 36, -36, -36)
    story = pymupdf.Story(
        html=content, user_css="body {font-family: sans-serif; font-size: 11pt;} img {max-width:100%;}"
    )
    with pymupdf.DocumentWriter(str(output)) as writer:
        more, number = True, 0
        while more:
            number += 1
            if number > MAX_PAGES:
                raise ConversionError(
                    f"В документе больше {MAX_PAGES} страниц. Разделите его на части.",
                    code="document_pages_limit",
                    parameters={"maximum": MAX_PAGES},
                )
            report(
                None,
                f"Верстаем PDF · страница {number}",
                code="progress_pdf_layout_page",
                parameters={"page": number},
            )
            device = writer.begin_page(page)
            more, _ = story.place(area)
            story.draw(device)
            writer.end_page()


def convert(source, output, target, options):
    import zipfile

    from infrastructure.engines.converters.archives import MAX_ENTRIES, MAX_EXPANDED, safe_member

    executable = pandoc()
    if not executable:
        from infrastructure.installation import component_hint, component_hint_info

        info = component_hint_info("markup")
        raise ConversionError(
            component_hint("Документы и разметка — Pandoc"), code=info["code"], parameters=info["parameters"]
        )
    extension = source.suffix[1:].lower()
    reader = READERS.get(extension, extension)
    prepared = source
    if extension in ("epub", "docx", "odt"):
        with zipfile.ZipFile(source) as archive:
            items = archive.infolist()
            if len(items) > MAX_ENTRIES or sum(i.file_size for i in items) > MAX_EXPANDED:
                raise ConversionError(
                    "Документ слишком большой после распаковки: максимум 500 МБ.",
                    code="document_expanded_limit",
                )
            for item in items:
                safe_member(item.filename)
    if extension in ("html", "htm"):
        prepared = output.parent / "clean-input.html"
        prepared.write_text(clean_html(read_text(source)), encoding="utf-8")
    elif extension in ("md", "markdown", "txt"):
        prepared = output.parent / "utf8-input.md"
        text = read_text(source)
        if extension == "txt":
            from html import escape

            prepared = output.parent / "plain-input.html"
            text, reader = "<pre>" + escape(text) + "</pre>", "html"
        prepared.write_text(text, encoding="utf-8")
    intermediate = output.parent / "parsed.html"
    report(None, "Читаем документ · Pandoc", code="progress_document_read")
    run(
        [
            executable,
            str(prepared),
            "--from",
            reader,
            "--to",
            "html5",
            "--standalone",
            *([] if extension in ("md", "markdown", "txt") else ["--embed-resources"]),
            "--sandbox",
            "--output",
            str(intermediate),
        ]
    )
    content = clean_html(intermediate.read_text(encoding="utf-8"))
    intermediate.write_text(content, encoding="utf-8")
    if target == "pdf":
        html_pdf(content, output)
    elif target in ("html", "htm"):
        output.write_text(content, encoding="utf-8")
    else:
        report(
            None,
            "Записываем " + target.upper() + " · Pandoc",
            code="progress_document_write",
            parameters={"format": target.upper()},
        )
        run(
            [
                executable,
                str(intermediate),
                "--from",
                "html",
                "--to",
                WRITERS.get(target, target),
                "--standalone",
                "--sandbox",
                "--metadata",
                f"title={output.stem}",
                "--output",
                str(output),
            ]
        )
    return [output]
