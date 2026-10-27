# Поиск готовых решений перед разработкой

Проверено 18 октября 2026 года. Сначала исследованы готовые приложения на GitHub, затем выбраны готовые движки. Собственные декодеры изображений, парсеры Office/PDF и медиа-кодеки не разрабатывались.

## Готовые приложения

| Проект | Что уже есть | Применимость |
| --- | --- | --- |
| [C4illin/ConvertX](https://github.com/C4illin/ConvertX) | Универсальный серверный конвертер на TypeScript/Bun/Elysia, Docker, пакетная обработка. Использует LibreOffice, FFmpeg, ImageMagick, Pandoc и другие CLI. AGPL-3.0. | Самый близкий готовый аналог; хороший выбор, если нужен максимально широкий набор форматов и устраивает развёртывание его стека. |
| [VERT-sh/VERT](https://github.com/VERT-sh/VERT) | Svelte/TypeScript, WebAssembly, локальная обработка; часть видео может требовать сервер. AGPL-3.0. | Хороший готовый интерфейс браузерной конвертации, но сложнее стек и тяжёлые WASM-движки. |
| [Stirling-Tools/Stirling-PDF](https://github.com/Stirling-Tools/Stirling-PDF) | Готовое приложение для PDF и преобразований Office. [Описание движков](https://docs.stirlingpdf.com/Functionality/The%20Technologies/) включает LibreOffice. | Хорошо для PDF-инструментов; для универсальной конвертации аудио/видео недостаточно. У репозитория есть собственные условия для отдельных компонентов — проверять LICENSE выбранной версии. |

## Выбор для Forma

Для небольшой понятной кодовой базы и запуска на имеющемся Windows без Docker выбран собственный тонкий интерфейс над готовыми библиотеками. Крупные проекты целиком не форкались. Практический подход аналогичен ConvertX: единая матрица форматов и отдельные адаптеры готовых конвертеров.

Если главная задача изменится на «тысячи редких форматов без разработки», рациональнее развернуть ConvertX целиком. У Forma сознательно уже охват, зато её структура короче и легче для изучения.

## Переиспользованные компоненты

| Компонент / исходники | Роль | Лицензия / примечание |
| --- | --- | --- |
| [Pillow](https://github.com/python-pillow/Pillow) | Чтение/запись изображений, многостраничный PDF из изображений | HPND; зависимости имеют свои лицензии |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) | HEIC/HEIF через libheif | BSD-3-Clause для обёртки; libheif — LGPL |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | Рендер страниц PDF | Apache-2.0/BSD-3-Clause, лицензии PDFium и сторонних компонентов |
| [pypdf](https://github.com/py-pdf/pypdf) | Объединение PDF и извлечение текстового слоя | BSD-3-Clause |
| [python-docx](https://github.com/python-openxml/python-docx) | Создание редактируемого DOCX движком pdf2docx | MIT |
| [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) | PDF → DOCX: восстановление таблиц, изображений, стилей и геометрии страниц | MIT у версии 0.5.13; активное сопровождение Artifex прекращено |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | Чтение геометрии и графики PDF для pdf2docx | AGPL-3.0 или коммерческая лицензия Artifex; лицензия pdf2docx не заменяет лицензию зависимости |
| [openpyxl](https://openpyxl.readthedocs.io/) | Чтение/запись XLSX | MIT; ссылка на исходники находится в официальной документации |
| [LibreOffice](https://github.com/LibreOffice/core) | Office-конвертация через headless CLI | MPL-2.0 и лицензии компонентов; устанавливается отдельно |
| [pywin32](https://github.com/mhammond/pywin32) | Адаптер установленного Microsoft Office | PSF; сам Microsoft Office требует отдельной лицензии |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | Аудио, видео и извлечение звука | LGPL/GPL в зависимости от сборки и включённых кодеков |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | Готовый бинарник FFmpeg для Windows/Linux/macOS | BSD-2-Clause для обёртки; бинарник имеет собственную лицензию |
| [FastAPI](https://github.com/fastapi/fastapi) | Готовый HTTP/API-слой | MIT |
| [filetype.py](https://github.com/h2non/filetype.py) | Определение бинарного формата без расширения по содержимому | MIT |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) и [tesserocr](https://github.com/sirfz/tesserocr) | Локальный OCR русского и английского; tesserocr 2.12.0 включает Tesseract 5.5.3 и Leptonica | Apache-2.0 / MIT; лицензии DLL в составе wheel |
| [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) | Модели rus, eng и osd; закреплены commit и SHA-256 | Apache-2.0, LICENSE рядом с моделями |
| [docxcompose](https://github.com/4teamwork/docxcompose) | Объединение распознанных и обычных Word-страниц с сохранением связей и изображений | MIT |
| [Swagger UI](https://github.com/swagger-api/swagger-ui) | Локальная интерактивная документация API | Apache-2.0; локальные JS/CSS и LICENSE находятся в `src/frontend/vendor/swagger` |

Это техническая сводка: при распространении собранного продукта учитывайте LICENSE/NOTICE конкретных версий и их бинарных зависимостей. В репозитории хранятся адаптеры, зависимости устанавливаются пакетным менеджером.

## Документация, по которой сделаны интеграции

PDF → Word обновлён 26 октября 2026 года. Используется pdf2docx 0.5.13 с PyMuPDF 1.26.7, NumPy и OpenCV. Конвертация идёт в отдельном процессе с таймаутом; ошибки отдельных страниц не скрываются. Результат содержит редактируемые абзацы и таблицы. OCR добавлен через Tesseract: фотографии и страницы без текста распознаются локально. Модели взяты из tessdata_fast, commit `87416418657359cb625c412a48b6e1d6d41c29bd`; SHA-256 проверяется при установке и сборке. Во время конвертации ничего не скачивается и не отправляется на сервер.

- [LibreOffice: параметры запуска и convert-to](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html).
- [Pillow: поддержка форматов](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html).
- [PDFium API через pypdfium2](https://pypdfium2.readthedocs.io/en/stable/python_api.html).
- [FFmpeg: CLI](https://ffmpeg.org/ffmpeg.html) и [контейнеры](https://ffmpeg.org/ffmpeg-formats.html).
