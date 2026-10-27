# Готовые движки дополнительных форматов

В Forma используются адаптеры к существующим проектам:

| Задача | Проект | Проверенная версия |
| --- | --- | --- |
| SVG → PNG, дальнейший экспорт | [resvg / resvg-py](https://github.com/baseplate-admin/resvg-py) | resvg-py 0.5.0 |
| RAW камер → RGB | [rawpy / LibRaw](https://github.com/letmaik/rawpy) | rawpy 0.27.1 |
| 7Z | [py7zr](https://github.com/miurahr/py7zr) | 1.1.4 |
| ZIP/TAR, gzip/bzip2/xz | Стандартная библиотека Python | Python 3.12 |
| HTML, Markdown, EPUB, FB2, DOCX | [Pandoc](https://github.com/jgm/pandoc) через [pypandoc](https://github.com/JessicaTegner/pypandoc) | Pandoc 3.9 / pypandoc-binary 1.17 |
| HTML → PDF | [PyMuPDF Story](https://github.com/pymupdf/PyMuPDF) | 1.26.7 |
| MOBI/AZW3 | [Calibre ebook-convert](https://github.com/kovidgoyal/calibre) | 9.17.0 |

Адаптеры находятся в `src/backend/app/converters/special_images.py`, `archives.py`, `markup.py`, `ebooks.py`. Здесь задаются ограничения, параметры и преобразование сообщений ошибок; парсеры RAW, SVG, 7Z и движки книг заново не написаны.

Исходные пакеты соответствующих версий Calibre/Pandoc находятся в `src/backend/resources/sources` и копируются в `_internal/resources/sources` в desktop-сборке. Calibre поставляется отдельной неизменённой папкой с его `LICENSE`; Pandoc — отдельным исполняемым файлом с `COPYRIGHT.txt`. Лицензии LibRaw/rawpy включаются с метаданными rawpy. Авторство и лицензии проектов сохраняются.

Официальные описания возможностей: [Pandoc](https://pandoc.org/MANUAL.html), [Calibre](https://manual.calibre-ebook.com/generated/en/ebook-convert.html), [resvg-py](https://resvg-py.readthedocs.io/en/latest/), [py7zr](https://py7zr.readthedocs.io/).
