# Проверки Forma 1.2.24

Итоговая проверка рефакторинга, 2 ноября 2026. Подробная история и критерии всех
этапов находятся в [REFACTOR-PLAN.md](REFACTOR-PLAN.md), структура — в
[CODE-MAP.md](CODE-MAP.md).

## Исходники и CI

[Windows CI 41076616016](https://github.com/VadimSokolovGit/forma-converter/actions/runs/41076616016)
успешно проверил commit `258e47e1d094654a276218fd85a77cf67e9a7a73` в ветке
`refactor/forma-1.2.24`: установка закреплённых зависимостей и движков, quick,
integration, 13 основных и 3 расширенных браузерных сценария.
Локально также прошли Ruff, 412 Python-тестов (1 платформенный пропуск),
3 добавленных теста извлечения Calibre и 74 Node-теста. Это отдельные прогоны,
а не заявленный единый прогон 415 тестов.

Скриншоты/отчёты локальных запусков сохранены в `storage/test-results/`.
Загрузка артефактов финального Windows CI не выполнена из-за квоты GitHub Actions;
workflow отдельно показывает предупреждение, журнал запуска доступен.
Jobs build и installer-lifecycle в этом branch CI пропущены по условию workflow;
их успешное выполнение в этом запуске не заявляется.

## Windows

Собраны Forma.exe, portable ZIP и один автономный MSI 1.2.24. Проверены соответствие
47 runtime-модулей исходникам, байтовое соответствие frontend, версия, включённые
движки и метаданные MSI. Все 6 cabinets встроены, внешних payload-файлов нет.

Настоящий frozen EXE прошёл пакетную конвертацию и частичный отказ, повороты и
сохранность оригиналов, PDF selection/reorder/OCR, editable DOCX, PNG/PDF,
архивные ZIP/7Z/TGZ/XZ round-trip, обработку цвета и EXIF/GPS, аудио, таблицы,
Office worker, кириллические пути, реальные пресеты и сохранение профиля после
перезапуска, сохранение результатов и очистку временных файлов.

Изолированный MSI TestMode с отдельными ProductCode/UpgradeCode и каталогом
`storage/msi-test/` прошёл установку базы, добавление компонентов, repair, upgrade,
отказ downgrade и удаление. Пользовательские данные и обычная установка сохранены.
После обновления bundled документации конечный MSI повторно собран и проверен по
метаданным, shell-регистрации и хешу; полный lifecycle выполнялся на TestMode,
а не на обычном пользовательском продукте.

| Артефакт | Размер, байт | SHA256 |
| --- | ---: | --- |
| `Forma-Setup-1.2.24-x64.msi` | 800412096 | `c7426c144ce509887e4d257a37cbb157309c2d0566155bb57c56a3072dbd247f` |
| `Forma.exe` | — | `4dddf58e59941116009aedc0ba08495a5bc1173248dbbe5255147ef769187a30` |

MSI опубликован в соседней папке `Установщик`; прежний MSI сохранён в
`storage/installer-baseline/`. Portable ZIP: `release/Forma-Windows-x64.zip`,
588210532 байта. Машинные отчёты: `docs/reports/1.2.24/installer.json`,
`msi-lifecycle.json` и журналы рядом.

## macOS

[macOS run 41072213180](https://github.com/VadimSokolovGit/forma-converter/actions/runs/41072213180)
на commit `7f6b2f917dd83ac73610496062bcf9877962fd26` успешно собрал оба native
компонента и один универсальный PKG. На arm64 и x86_64 прошли platform tests,
сборка, проверка компонентов, автоматический выбор CPU, установка в
`/Applications/Forma.app`, запуск окна Cocoa и реальные frozen-конвертации:
PNG→JPEG/PDF/TXT, CSV→JSON, Markdown→HTML, WAV→MP3, HTML→MOBI.
Проверены холодное/горячее открытие файла с фото-пресетом.

Оба `installer.json` и `native-smoke.json` имеют `passed: true`.
Архивы доказательств сохранены в draft release `macos-ci-41072213180` и локально
в `release/installers/macos/installer-checks-{arm64,x86_64}.zip`.

Проверенный `Forma-Setup-1.2.24-macOS.pkg`: 1416798282 байта, SHA256
`342c55723f5a4f5be50fd0a84114c8bf69a8fe17b00d1a5a0a740cb96312a91e`.
Финальный шаг публикации Actions получил 403 от служебного токена; после явного
согласия пользователя тот же пакет опубликован через его учётную запись в
[релизе macos-installer-v1.2.24](https://github.com/VadimSokolovGit/forma-converter/releases/tag/macos-installer-v1.2.24).
Релиз `430886401` опубликован (`draft: false`), содержит ровно один PKG;
asset `699648467` имеет указанные размер и SHA256. Локальный файл также проверен
по SHA256. Отчёт публикации: `docs/reports/1.2.24/macos-release.json`.

## Ограничения

- Windows Sandbox и чистая Windows VM недоступны; проверка выполнена в отдельном
  TestMode на текущем Windows-хосте. Чистая VM не считается проверенной.
- Визуальная проверка рамки нативного Windows-окна не подтверждена Computer Use.
  Браузерные сценарии, frozen API и конвертации проверены фактически.
- macOS требует 15+. Developer ID и нотариализация Apple не настроены;
  проверка ad-hoc подписи прошла, доверенная подпись Apple не заявляется.
- Квота GitHub Actions ограничила сохранение Windows CI-скриншотов. macOS PKG и
  отчёты доставлены через private releases. Репозиторий остаётся приватным.
