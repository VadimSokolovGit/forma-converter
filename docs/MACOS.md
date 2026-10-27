# Forma для macOS

27 октября 2026 года нативная сборка и проверка приложения прошли на Apple Silicon и Intel. [Пакеты и отчёты сборки](https://github.com/VadimSokolovGit/forma-converter/actions/runs/40572803014). Для обеих архитектур проверены семь конвертаций и настоящее окно Cocoa. Сборка на Windows не создаёт Mac-пакет.

## Получить приложение через GitHub

1. Открыть Actions → **Build macOS application** → **Run workflow**.
2. Дождаться обеих сборок: Apple Silicon (`arm64`) и Intel (`x86_64`).
3. Скачать соответствующий артефакт `Forma-macOS-…`, распаковать ZIP GitHub.
4. Открыть DMG и перетащить Forma в Applications.

Текущая минимальная система — **macOS 15**: закреплённый Tesseract поставляется
с нативными wheels для этой версии. Движки FFmpeg, Pandoc, Calibre и модели
русского/английского OCR включаются в приложение; интернет при конвертации не нужен.
Для направлений, требующих Office, отдельно нужен LibreOffice в `/Applications`.
Microsoft Office через Windows COM на Mac не используется.

## Проверки

Перед выпуском DMG сценарий проверяет подпись структуры `.app`, реальные
PNG → JPEG/PDF, CSV → JSON, Markdown → HTML, WAV → MP3, HTML → MOBI,
русский и английский OCR. Затем запускает настоящее окно Cocoa/WebKit и
проверяет локальную страницу. В артефакте `macOS-checks-…` сохраняются результаты
и разрешённые версии Python-зависимостей. Две архитектуры собираются нативно
на отдельных [macOS runners GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).

## Подпись и распространение

По умолчанию пакет подписывается локальной ad-hoc подписью для проверки целостности.
Это **не** Developer ID и не нотариализация Apple. На другом Mac Gatekeeper
может блокировать такой пакет. Для публичной продажи нужен сертификат Apple
Developer ID, подпись вложенных движков и нотариализация; эти учётные данные
в репозитории не хранятся. Отключение защиты macOS сценарии не выполняют.

## Локальная сборка на Mac

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/requirements-macos.txt
bash tools/build-macos.sh
```

Данные, история и журналы: `~/Library/Application Support/Forma`.
Открытие результата использует системный `open`, показ файла — `open -R`.
Окно использует системный WebKit и не требует Windows WebView2.
Файлы сборки находятся в `release/installers/macos`, промежуточные — в `storage`.

Calibre закреплён по версии и SHA-256 в `config/macos-engines.json`;
источник контрольной суммы — [официальный релиз Calibre](https://github.com/kovidgoyal/calibre/releases/tag/v9.17.0).
Исходники Calibre/Pandoc и лицензии моделей включаются в ресурсы сборки.

Для Intel закреплён rawpy 0.25.1 — последняя версия с нативным wheel для этой архитектуры. Apple Silicon использует rawpy 0.27.1. Это исключает скрытую компиляцию RAW-движка при установке зависимостей.
