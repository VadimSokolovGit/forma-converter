# Переход к целевой структуре Forma

План структурной миграции из 9 этапов завершён и проверен: **9 из 9 (100%)**.
Результаты прежнего функционального рефакторинга из [REFACTOR-PLAN.md](REFACTOR-PLAN.md)
сохранены. Начало: 2 ноября 2026; завершение: 3 ноября 2026.
Итог: [VERIFICATION-STRUCTURE-1.2.24.md](VERIFICATION-STRUCTURE-1.2.24.md).

Исходный commit: `1adfe3033efd7ffe622cf2021bc898ea50fe8c64`, версия приложения 1.2.24.
На этапе 1 файлы приложения, тестов, инструментов и сборок не перемещались.

## Целевая структура

```text
src/
  backend/
    domain/                 модели, настройки, статусы и чистые правила
    services/               сценарии работы и необходимые им порты
      ports.py              интерфейсы IO, движков, хранения и исполнения
    infrastructure/         реализации портов
      engines/              capabilities и конвертеры
      workers/              изолированные worker entrypoints
      processes/            процессы, пул исполнения, отмена и IPC
      storage/              история, профили, временные файлы и выдача
      files/                fingerprint, определение формата, доступ к файлам
      editors/              обработка изображений и сканов
      VERSION               единственная версия приложения после этапа 3
    api/                    HTTP-маршруты, factory, transport errors
    desktop/                окно, bridge, системная интеграция, native launcher
    bootstrap.py            сборка конкретных зависимостей приложения
    run.py                  стабильный web launcher
    desktop.py              временный совместимый CLI launcher
    resources/              существующие ресурсы движков и лицензии
    pyproject.toml          зависимости и описание Python-пакетов
  frontend/
    app.js                  создание/освобождение контроллеров
    theme.js                раннее применение темы
    docs.js                 entrypoint документации
    features/               конвертация, сжатие, архивы, редакторы и настройки
    shared/                 карточки, диалоги, API/bridge, переводы, lifecycle
      styles/               tokens, общие и компонентные стили
    index.html
    assets/                 существующие изображения, значки, шрифты
    vendor/                 существующие сторонние библиотеки
tests/
  unit/                     изолированные Python и Node контракты
  integration/              API, IO, движки и платформенные проверки
    frozen/                 отдельные CLI-проверки готовой сборки
  browser/
    support/                общий server/browser runtime и fixtures
  installer/                установка, repair, upgrade, downgrade, удаление
  fixtures/                 общие данные/генераторы тестовых файлов
  conftest.py               только действительно общие fixtures
tools/
  build/                    сборка, зависимости, подготовка ресурсов
  packaging/                MSI/PKG/portable, layout и финализация
  diagnostics/              инспекция, снимки, сравнения и benchmarks
  test.py                   стабильная команда запуска проверок
  check.ps1                 стабильная обёртка проверок
  setup.*, start.*          стабильные пользовательские команды
```

`bootstrap.py`, launchers, fixtures и ресурсы — необходимые уточнения предложенного
дерева, а не дополнительные слои бизнес-логики. Существующие `config/`, `deploy/`,
`requirements/`, `.github/workflows/`, `docs/`, `release/` и `storage/` остаются
на своих местах. Генерируемые `.venv`, cache, build и egg-info не входят в перенос.

Папки services/infrastructure уточняются по реальному коду без создания пустых
классов и интерфейсов для каждой функции. Порты нужны для реальных границ IO.

## Правила зависимостей

Стрелка обозначает допустимый импорт: `A → B` означает, что A использует B.

| Слой | Допустимые внутренние зависимости | Запрещено |
| --- | --- | --- |
| domain | domain | services, infrastructure, api, desktop, bootstrap, legacy app |
| services | domain, services и собственные ports | concrete infrastructure, api, desktop, bootstrap |
| infrastructure | domain, интерфейсы из services.ports | HTTP/native adapters и реализация сценариев services |
| api | domain, services; bootstrap только при сборке приложения | desktop; прямые движки/файловые хранилища из маршрутов |
| desktop | domain, services; bootstrap при запуске | внутренности HTTP-маршрутов как бизнес-API |
| bootstrap | domain, services, infrastructure | обратный импорт bootstrap из внутренних слоёв |

Уточнение transport-границы этапа 5: runtime config/version и OS-интеграция
native-оболочки являются адаптерными зависимостями. Upload streaming, download
responses и file grants остаются в transport. Маршруты не импортируют реализации
движков или repository: определение формата/листы/preview идут через services/ports.
Прежние тонкие app request translators сохраняются для совместимых ошибок и
подмен discovery; второй реализации бизнес-сценариев в них нет.

Domain не открывает файлы, не запускает процессы/потоки, не читает окружение,
не обнаруживает движки и не создаёт сервер. `Path` как значение допустим;
`Path.stat/open/resolve` с обращением к среде относится к infrastructure.
Pydantic для существующих моделей допустим: смена библиотеки не входит в задачу.
Domain не знает HTTP-коды. Коды и параметры ошибок сохраняются, transport adapter
преобразует их в прежние HTTP-ответы и desktop-сообщения.

Services получают хранилище, движки, scheduler, временные ресурсы и progress/cancel
через параметры/необходимые интерфейсы; конкретные экземпляры создаёт bootstrap.
Infrastructure может импортировать определения ports, но не фасады сценариев.
Ports не импортируют реализации. Запрещённые импорты внутри функций и TYPE_CHECKING
тоже проверяются; перенос импорта внутрь функции не исправляет зависимость.

Web factory в `api/main.py` получает собранные зависимости. Desktop поднимает тот же
API через публичную factory/LocalServer для общего frontend; это разрешённая связь
на уровне запуска, а не импорт обработчиков маршрутов в desktop-сервисы.

Frontend: shared не импортирует features; features используют shared, а связи
между функциями связывает app.js через явные параметры/события. Общие переводы
переносятся из features/preferences в shared/i18n; контроллер выбора языка остаётся
в features/preferences. Shared не обращается к Python напрямую: только API/bridge.
Импорт модуля не монтирует DOM и не запускает polling. Сторонние assets не редактируются.

## Карта переноса и фактический аудит

Полный перечень: [architecture/migration-map.csv](architecture/migration-map.csv).
В CSV указаны исходник, целевой путь/пути, действие, этап и примечание.
Точка с запятой в target означает разделение одного файла, а не копирование его
целиком в несколько слоёв. Путь с action=keep остаётся прежним.

Инвентаризация включает 303 отслеживаемый файл: 276 перемещений, 14 разделений,
1 извлечение launcher с обёрткой, 1 переходный пакет и 11 файлов на прежних местах.
Это число файлов, не оценка сложности и не процент готовности. Для 92 Python-файлов
backend AST-аудит нашёл 340 вхождений внутренних импортов, включая локальные импорты.
Отчёт с исходными SHA256 и строками импортов: `storage/architecture-stage1-audit.json`.
Воспроизводящий служебный скрипт: `storage/architecture-stage1-audit.py`.
AST не доказывает отсутствие динамических импортов и побочных эффектов.

Ресурсы backend, HTML, assets/vendor, deploy/config/workflows не перемещаются;
их пути и ссылки обновляются на соответствующем этапе. CSV — карта владельцев
кода, а не полный список всех ссылок, которые придётся исправить.

| Текущий код | Решение перед переносом |
| --- | --- |
| app/models, settings, input_files, job_status, execution_plan | Domain-модели и чистые правила; сохранить JSON, ID, старый Options и миграцию истории |
| app/errors | ConversionError/категории в domain; PreparationError отделить от HTTP status_code, сохранить внешний ответ адаптером |
| app/formats | Матрица и engine_for в domain; capabilities() через port, без импорта обнаружения движков из domain |
| app/presets | Модели в domain, операции в services, JSON/locks в infrastructure/storage |
| app/jobs | Фасад сценариев в services; создание JobHistory/Scheduler/Execution/Downloads в bootstrap |
| app/job_history, job_scheduler, job_downloads | Разделить файловое/поточное исполнение и правила сценариев; сохранить locks, callbacks, pins и восстановление |
| app/execution, local_files | Разделить cancel/progress контракты, filesystem/IPC и допуск локальных входов |
| app/image_editor, scan_editor, archive_contents, preview | Services управляют сценарием; Pillow, workers, archive IO и рендер — infrastructure; ScanSettings — domain |
| app/converters и *_worker | Infrastructure; все динамические команды и frozen flags обновить вместе с hiddenimports |
| app/api и forma_desktop | Перенести адаптеры после выделения зависимостей; URL, bridge и native интеграция сохраняются |

Обнаруженные места обязательной проверки:

- `settings.py` импортирует PreparationError; механический перенос оставит HTTP-поле
  в domain. `formats.py` импортирует capabilities; сначала разделить данные и discovery.
- `JobStore.__init__` создаёт конкретные компоненты и запускает загрузку/очистку;
  это не должно происходить при простом импорте domain или services.
- `paths.resolve_paths()` вычисляет корень через parents[3]. После углубления файла
  этот расчёт нельзя сохранять без проверки source, frozen и env overrides.
- `desktop.py` и целевой пакет desktop имеют одно имя. Старый файл остаётся
  launcher, реализация уходит в desktop/__main__.py; импорт desktop и CLI проверить
  отдельно. Worker flags обрабатываются до создания окна, freeze_support сохраняется.
- Python `-m app.*_worker`, `app.main:app`, hiddenimports и code-cache prefixes в обоих
  spec требуют явного обновления; обычный pytest не доказывает полноту frozen bundle.
- pyproject сейчас включает только app*/forma_desktop* и app/VERSION. После переноса
  нужны новые packages.find/package-data, metadata reader и проверка lock metadata.
- Browser runtime и многие tools вычисляют root через __dirname/parents[1]; обновить
  после углубления. Строки CSS/JS в HTML, тестах, screenshots и integrity manifests
  тоже зависят от текущих путей.
- Unit маркируются по config/test-suites.json, а общий conftest импортирует app.main.
  Размещение в unit само по себе не обеспечивает изоляцию: тяжёлые fixtures разделить
  на этапе 7. Frozen CLI scripts не запускать случайно как pytest suites.

## Совместимость и порядок перехода

Сохранить URL/HTTP-коды и схемы запросов/ответов, bridge methods, CLI/worker flags,
ID и параметры файлов, форматы профилей/истории, пользовательские каталоги,
автосохранение и оригиналы. Не менять версию или зависимости только ради плана.

Сначала переносится реализация, затем все её потребители; временная обёртка старого
пути делегирует единственной реализации. Новые модули не импортируют legacy app.
Для модулей, которые тесты monkeypatch-ят, простой re-export не гарантирует
совместимость: обновить тестовые точки внедрения и проверить состояние/одиночность.
Обёртки не должны дублировать хранилища, фоновые потоки и global state.

Удалять старые пути можно после проверки tracked/import/string ссылок, CLI, package
discovery и frozen build. Переходные импорты перечисляются явно и не становятся
новой постоянной архитектурой. Нельзя массово заменять строки app без разбора.

После каждого переноса — проверка импортов и затронутых контрактов. Перед этапом 9
выполняются все source/browser группы, затем новый frozen bundle и установщики.
Пользовательскую установленную программу и данные не заменять для промежуточных тестов.
Установщики 1.2.24 на этапе 1 остаются прежними. Недоступные проверки отмечать отдельно.

## Этапы и критерии выхода

- [x] **1. Архитектура и baseline.** Целевое дерево, правила импортов, карта каждого
  файла в выбранном scope, риски путей и compatibility; выполненные исходные проверки
  с точными результатами/пропусками/ошибками. Нет изменений исполняемого кода.
- [x] **2. Domain.** Модели/правила перенесены, mixed modules разделены; domain не
  импортирует внешние слои и не выполняет IO; старые профили/история читаются.
- [x] **3. Infrastructure.** Движки, процессы и хранилища выделены; необходимые ports
  определены; конвертации, отмена/cleanup и worker entrypoints проверены.
- [x] **4. Services.** Сценарии используют domain/ports; concrete wiring вынесен;
  web/local запуск, повтор, очередность, редакторы и архивы проверены.
- [x] **5. API/desktop.** Канонические пакеты и factory/launchers работают;
  URL/bridge/CLI совместимы, desktop startup и loopback проверены.
- [x] **6. Frontend.** Features/shared/styles физически перенесены; shared не зависит
  от features; все 16 browser suites, темы/языки и cleanup прошли.
- [x] **7. Tests.** Каталоги unit/integration/browser/installer физически существуют;
  discovery и fixtures разделены; прежние test IDs/сценарии учтены без потерь.
- [x] **8. Tools/docs/CI.** Скрипты в build/packaging/diagnostics, старые пользовательские
  команды работают; ссылки, workflow и spec согласованы с реальным деревом.
- [x] **9. Итог.** Проверены разрешённые зависимости и динамические entrypoints,
  source/browser тесты и новые Windows/macOS сборки, доступный installer lifecycle,
  история/профили/результаты; ограничения перечислены, карта проекта актуальна.

Процент нового плана считается отдельно от прежних 14 этапов. Один подготовленный
план не означает, что выполнены переносы этапов 2–9. Автоматизация не создаётся.

## Исходные проверки этапа 1

Машинный baseline: [architecture/baseline-2026-11-02.json](architecture/baseline-2026-11-02.json).
Он содержит commit/версию, результаты, идентификаторы 416 Python-кейсов и 74
Node-кейсов, SHA256 303 исходного файла из карты и хеш самой CSV.

| Проверка | Фактический результат |
| --- | --- |
| Dependency metadata/locks | Прошла, 0.42 с |
| Ruff backend/tools/tests | Прошёл, 0.34 с |
| Полный pytest | 415 passed, 1 skipped, 1 warning; 300.68 с по pytest |
| Node | 74 passed, 0 failed/skipped |
| Основные browser suites | Все 13 прошли на Edge |
| Дополнительные browser suites | Все 3 прошли на Edge |
| Карта переноса | 303 уникальный существующий исходник; пути/этапы проверены |
| Неизменность кода | SHA256 всех 303 файлов совпали с исходным снимком |
| Документация | Локальные ссылки и git diff --check прошли |

Первый запуск `.venv/Scripts/python.exe tools/test.py all --browser msedge`
завершился ошибкой подготовки браузера после успешных dependencies/lint/python/Node.
В нём не был задан NODE_PATH. Повтор с NODE_PATH также выявил отсутствие Playwright
в config/ui-tests/node_modules. После `npm ci --prefix config/ui-tests --ignore-scripts`
из существующего lock-файла выполнены отдельно, последовательно:

```powershell
$env:NODE_PATH = Join-Path $PWD 'config/ui-tests/node_modules'
.venv/Scripts/python.exe tools/test.py browser --browser msedge
.venv/Scripts/python.exe tools/test.py browser-extended --browser msedge
```

Версии приложения/зависимостей и package-lock не менялись. Установлены только
отсутствовавшие тестовые npm-пакеты в игнорируемую папку. Единый первоначальный
all-run не объявляется успешным: успешны перечисленные группы после исправления
тестового окружения. Оба неудачных setup-запуска сохранены в baseline.

Каталоги журналов/снимков относительно корня проекта:

- `storage/test-results/runs/20261102-011003-19192/` — dependencies/lint/Python/Node,
  затем неудачная подготовка браузера; Python junit.xml содержит все 416 кейсов.
- `storage/test-results/runs/20261102-011535-25484/` — повтор до установки Playwright.
- `storage/test-results/runs/20261102-011619-17172/` — 13 успешных browser suites.
- `storage/test-results/runs/20261102-011829-864/` — 3 успешных расширенных suites.

Один Python-пропуск: `tests.test_macos.test_native_finder_service_provider`,
причина `Native Cocoa test requires macOS`. Он не считается успешным тестом.
Существующее предупреждение Starlette/httpx о deprecated TestClient сохранено.
Нативные сборки и installer lifecycle заново на этапе 1 не выполнялись: исполняемый
код не менялся. Исторические релизные проверки 1.2.24 находятся в
[VERIFICATION-1.2.24.md](VERIFICATION-1.2.24.md); новый baseline их не подменяет.

## Итог этапа 1 (история)

Этап 1 завершён: дерево, направления импортов, карта, compatibility-границы,
baseline и ограничения записаны. Внесены только документация и снимок baseline;
приложение, тесты и tools не изменены. Git-коммит исходного baseline указан выше,
установщики и пользовательские данные не заменялись, автоматизация не создавалась.

Следующий этап 2 — выделить domain, предварительно разделив errors/formats,
модели presets и ScanSettings. Проверить отсутствие IO и запрещённых импортов,
совместимость Options/JSON, постоянные ID, статусы и повтор части задания.
Этапы 2–9 в рамках первого поручения не начинались.


## Этап 2 — завершён и проверен

Канонические модели/правила выделены в src/backend/domain: 16 Python-модулей,
включая __init__.py. Старые app/* пути сохраняют совместимые экспорты тех же
классов и функций, без дублирования моделей/состояния. См. [DOMAIN.md](DOMAIN.md).

Изменения:

- Перенесены модели заданий, настройки/Options, постоянные ID, статусы и переходы,
  план и бюджеты, категории ошибок, notices и старое позиционное правило повтора.
- Из смешанных модулей отдельно извлечены матрица форматов, модели профилей и
  ScanSettings. Обнаружение движков, PresetStore и scan worker adapter остаются
  в app до этапов 3–4. Services/infrastructure ещё не считаются выделенными.
- Domain RuleError не содержит HTTP-статуса. app.job_preparation и app.filenames
  сохраняют прежние PreparationError 400/429, текст и metadata. Прямой внутренний
  UserSettings.validate_operation теперь выдаёт RuleError; это описано явно и
  проверено, а не скрыто переименованием исключения.
- Cancelled определяется только в domain.errors; старый app.execution.Cancelled —
  тот же тип. Чистая проекция финального прогресса принимает now; InputTracker,
  locks, throttling и системные часы остались в app. Это уточнение первоначальной
  CSV: input_progress нельзя переносить целиком как чистый модуль.
- Добавлены проверки границы, изолированного импорта, идентичности legacy exports,
  clock injection, отмены и старых JSON. Сканер локализационных кодов включает domain.
- Setuptools включает domain*. Обновлена editable-регистрация без зависимостей.
  В пяти locks изменён только pyproject digest, тела/версии/хеши пакетов совпали с
  baseline. VERSION остаётся app/VERSION, версия приложения 1.2.24 не изменялась.
- Оба spec явно добавляют source path перед collect_submodules('domain'); будущая
  frozen integrity-проверка включает domain. Реальный discovery нашёл все 16 модулей,
  синтаксис обоих spec проверен. Это не заменяет новый native build.

Проверки:

| Проверка | Результат |
| --- | --- |
| Первый целевой набор | 50 passed |
| Полный sequential all-run | Все 20 групп успешны: dependencies/Ruff/Python/Node/16 browser suites |
| Python | 432 passed, 1 skipped, 1 предупреждение, 319.64 с по pytest |
| Сравнение test IDs | Все 416 baseline-кейсов сохранены; 17 новых domain-кейсов |
| Node | 74 passed, без пропусков |
| Browser на Edge | Все 13 основных и 3 расширенных сценария прошли |
| Последние уточнения guard/localization/spec | Отдельный повтор: 30 passed; это пересекающиеся кейсы, не ещё 30 уникальных тестов |
| Сравнение с 1adfe30 | JSON-схемы Job/Options/Preset/ScanSettings, defaults, группы/матрица форматов и имена совпали |
| Python wheel | Собран; 16 domain-файлов совпали с исходниками байт-в-байт |
| Зависимости | Project metadata/версия/extras и тела всех 5 locks неизменны |

Постоянный отчёт: [architecture/domain-stage2-verification.json](architecture/domain-stage2-verification.json).
Полный run: storage/test-results/runs/20261102-012958-23528/ — result.json,
Python junit.xml, Node/browser output.log и скриншоты. Финальные 30 проверок:
storage/architecture-stage2/final-junit.xml. Сравнение JSON-контрактов и wheel:
storage/architecture-stage2/contracts-result.json. Metadata/locks:
storage/architecture-stage2/dependency-metadata.json.
Первый служебный запуск сравнения JSON остановился на кодировке stdout Windows;
повтор с явным -X utf8 прошёл. Это не была ошибка приложения или несовпадение схем.

Ограничения: native Cocoa test пропущен на Windows, прежнее Starlette/httpx
предупреждение сохраняется. Новые EXE/MSI/PKG, native macOS CI и installer lifecycle
на этапе 2 не выполнялись; оба изменённых spec требуют реальной сборки на этапе 9.
Ранее опубликованные установщики не заменялись. Исторические baseline/CSV этапа 1
сохранены; новая карта фактического domain — DOMAIN.md и обновлённый CODE-MAP.md.

По завершении этапа 2 следующим был **3 — infrastructure**. Его результаты
записаны ниже; в рамках самого второго поручения он не выполнялся.


## Этап 3 — завершён и проверен

Конкретные адаптеры выделены в infrastructure. Подробности и текущее дерево:
[INFRASTRUCTURE.md](INFRASTRUCTURE.md). Перенесены 49 реализаций; пакет содержит
57 Python-файлов с __init__. Domain содержит 18 файлов, services пока 2 файла
с определениями портов, а не реализациями сценариев.

Изменения:

- Движки и discovery, isolated workers, CLI runner/process tree, resource budget,
  progress IPC, executor/futures, хранилища, downloads/pins/ZIP, leases, previews,
  low-level редакторы и fingerprint доступны по каноническим infrastructure путям.
- 49 module aliases сохраняют один объект и его cache/locks/thread-local/config;
  registry config/backend-module-aliases.json совпал с фактическими shim-файлами.
  Старые python -m app.*_worker работают; новые source-команды канонические.
- Из IO вынесены чистые правила восстановления/retention/выдачи/удаления,
  классификация ошибок и проверки новых профилей. Отмена и правила домена остаются
  независимыми от инфраструктуры. Callback-сценарии и JobStore пока в legacy app.
- Порты JobRepository, TaskExecutor/SubmittedTask, CancellationToken и CapabilityProvider
  реально используются адаптерами; infrastructure не импортирует implementations
  services, legacy app, HTTP или desktop.
- VERSION перемещён в infrastructure/VERSION как единственный source. Значение 1.2.24
  не менялось. Readers, setuptools package discovery/data, PowerShell defaults,
  workflow assertion и spec обновлены; зависимости/extras/lock bodies сохранены.
- Проверены source/frozen ветки поиска OCR после изменения глубины __file__.
  При изменении PowerShell-ссылок сохранены исходные BOM/CRLF. Обновлены карта кода,
  архитектура, зависимости и developer instructions.

Проверки:

| Проверка | Результат |
| --- | --- |
| Первый целевой набор | 77 passed |
| Новые architecture/ports/alias/worker/cancel проверки | 59 passed |
| Полный последовательный all-run | Все 20 групп успешны |
| Python | 491 passed, 1 skipped, 1 предупреждение, 309.53 с по pytest |
| Сохранность прежних кейсов | Все 433 кейса этапа 2 учтены, добавлены 59 |
| Автоматические ID | 3 param IDs изменились с app.converters.* на infrastructure.engines.converters.*; соответствия записаны явно, сценарии не удалены |
| Node и браузер | 74 Node, 13 основных + 3 расширенных browser suites на Edge прошли |
| Реальные процессы | Старый/новый conversion-worker CSV→JSON; отмена своего дочернего процесса и удаление lease |
| Последнее уточнение process test cleanup | Отдельно 1 passed: PID+create_time и ожидание полного marker; пересекается с full-run |
| Контракты | Вся OpenAPI-схема (17 HTTP-путей), 4 модельные JSON-схемы, defaults и engine matrix совпали с точным working snapshot этапа 2 |
| Python wheel | Свежий build без прежнего cache; все 167 пакетных Python-файлов совпали с source, единственный VERSION по новому пути |
| Build configuration | Реальный discovery infrastructure/domain/services, синтаксис обоих spec, всех tools PS1 и workflow YAML прошли |
| Dependencies | Версия/project extras/direct pins и тела всех 5 locks не менялись |
| CapabilityProvider | Явный fake provider и отсутствие discovery при check_engines=False проверены |

Постоянный отчёт: [architecture/infrastructure-stage3-verification.json](architecture/infrastructure-stage3-verification.json).
Полный run: storage/test-results/runs/20261102-015931-24080/ (result.json, Python
junit.xml, Node/browser logs и снимки). Первые 59 новых проверок:
storage/architecture-stage3/boundaries-junit.xml; уточнённый process case:
final-cancellation-junit.xml в том же каталоге. Там же contracts-result.json,
packaging.json и dependencies.json.

Точный снимок всего рабочего состояния кода/инструментов до переноса, включая
незакоммиченные изменения этапа 2: storage/architecture-stage3/before.zip и
before-sha256.json. Откат/reset не выполнялся. Первоначальная проверка ID по
буквальному равенству обнаружила 3 автоматических переименования module-параметров;
проверено явное однозначное соответствие, пропавших сценариев нет. Снимки baseline
и отчёты этапов 1–2 не переписывались.

Ограничения: Cocoa test пропущен на Windows, прежнее Starlette/httpx предупреждение
сохраняется. Новые native EXE/MSI/PKG, подпись, native macOS CI и installer lifecycle
не запускались — остаются этапом 9. Синтаксис/discovery/wheel не объявляются такой
проверкой. Опубликованные установщики и пользовательская установка не заменялись.

Следующий незавершённый этап **4 — services**: сценарии создания/выполнения заданий,
редакторы/архивы/профили и сборка concrete dependencies за пределами сервисов.
В текущем поручении этап 4 не начинался. Автоматизация не создавалась.


## Этап 4 — завершён и проверен

Сценарии выделены в services, root wiring — src/backend/bootstrap.py. Services не
импортируют app/infrastructure/bootstrap/HTTP/desktop, IO и часы через ports.
Новые domain helpers operation_rules/conversion_results/scan_inputs содержат
общие чистые правила. Web/native используют Editor/Archive/Preview services;
JobStore/PresetStore старого вида создаются в bootstrap, поведение в service bases.
App preparation/local adapters сохраняют прежние исключения и HTTP-коды.

Проверки до full-run: 67 integration/targeted прошли, затем 92 boundary/port guards,
и 16 окончательных service cases с обоими Native scan adapter режимами прошли.
Первый targeted запуск остановился на аннотации PresetRepository.list, скрывавшей
builtin list; добавлены future annotations, повтор 67 успешен. Это не считается
успешным первым запуском. В новых fake-data enum исправлен корректным JobStatus.

Снимок storage/architecture-stage4/before.zip изначально пропустил код
infrastructure/storage из-за слишком общего фильтра. Оригинал сохранён; пять
файлов восстановлены в before-complete.zip из проверенного wheel этапа 3, SHA256
сверены со stage3 report. Все canonical hashes stage3 совпали. Аудит:
storage/architecture-stage4/snapshot-recovery.json. Фильтр helper исправлен, но
extract-services.py повторно запускать нельзя. Публичные файлы не откатывались.

Contracts comparison с полным before-complete.zip прошёл: вся OpenAPI (17 путей),
схемы Job/Options/Preset/ScanSettings, defaults, catalog, engine matrix совпали.
Отчёт storage/architecture-stage4/contracts-result.json.

Итоговые проверки:

| Проверка | Результат |
| --- | --- |
| Полный последовательный all-run | Все 20 групп успешны |
| Python | 509 passed, 1 skipped; прежнее Starlette/httpx предупреждение |
| Node и браузер | 74 Node и 16 browser suites на Edge прошли |
| Последнее изменение upload-preview | 14 профильных API/RAW/comparison проверок прошли после full-run; пересекаются с полным набором |
| Сохранность сценариев | Все 492 кейса этапа 3 учтены; один param ID переназван на bootstrap, добавлено 18 кейсов (16 services + 2 aliases) |
| Контракты | Вся OpenAPI (17 путей), 4 модельные схемы, defaults, catalog и engine matrix совпали |
| Python wheel | Свежий wheels-final-v3: все 184 Python-файла совпадают с source, включая bootstrap; единственный VERSION |
| Packaging | Discovery и синтаксис обоих spec прошли; зависимости, extras, версия и тела 5 locks сохранены |
| Границы | Services импортируются с заблокированными infrastructure/bootstrap/app/UI; сценарии проверены через fake ports |

Постоянный отчёт: [architecture/services-stage4-verification.json](architecture/services-stage4-verification.json).
Подробная структура: [SERVICES.md](SERVICES.md). Полный run:
storage/test-results/runs/20261102-023922-30656/. Финальные профильные проверки:
storage/architecture-stage4/final-preview-junit.xml. Финальный wheel:
storage/architecture-stage4/wheels-final-v3/forma_converter-1.2.24-py3-none-any.whl;
SHA256: 03b8e85415c04f04ed8eb80f84ab757a9561a0724297c150d51b674c278f5d57.
Ранние wheel в wheels/ и wheels-final/ предшествуют финальным изменениям.
Кандидат wheels-final-v2 пропустил infrastructure/storage и отклонён; исправленный
wheels-final-v3 содержит все 184 Python-файла, проверенные побайтово после сборки.

Ограничения: Cocoa test требует macOS и пропущен на Windows. Новые native
EXE/MSI/PKG, подпись, macOS CI и installer lifecycle не выполнялись — этап 9.
Wheel/discovery/source-тесты не заменяют проверку frozen-сборки. Опубликованные
установщики не заменялись. Пользовательские изменения и данные сохранены.

Следующий этап **5 — API и desktop**: физический перенос HTTP/native адаптеров
в канонические пакеты с сохранением маршрутов, bridge-контрактов и launchers.
В текущем поручении этап 5 не начинался. Автоматизация не создавалась.


## Этап 5 — завершён и проверен

HTTP-реализации перенесены в src/backend/api (15 Python-файлов), native-адаптеры —
в src/backend/desktop (11). Подробнее: [API-DESKTOP.md](API-DESKTOP.md).

Изменения:

- api/main.py содержит public create_app(*, store_factory=None), lifecycle и static
  frontend; каждая очередь создаётся при lifespan, закрывается при штатном/ошибочном
  завершении. Desktop вызывает публичную factory, а не внутренние HTTP handlers.
- Web CLI находится в api/web.py; native startup/logging/worker dispatch —
  desktop/launcher.py. Старые run.py/desktop.py работают, добавлены python -m api
  и python -m desktop. Сохранены аргументы, loopback, secondary-instance focus и flags.
- app.main, 11 app.api.* и 8 forma_desktop.* стали module aliases. Registry содержит
  71 запись и совпадает с shim-файлами. Старые imports используют один canonical object.
- InspectionService/FileInspector связывает определение формата и чтение листов
  через bootstrap. HTTP/native вызывают service port; маршруты не импортируют engines
  или file repositories. Сравнение оригинала использует LocalInputsService.
- Тонкие compatibility request translators app.errors/filenames/job_preparation/formats/
  local_files сохранены: прежние исключения, HTTP status и discovery patch points
  остаются общими. Бизнес-проверки в них не дублируются. Config/version и native OS IO
  остаются transport-зависимостями; это явно отражено в описании границ.
- Setuptools и оба spec включают api/desktop; cache guard охватывает новые packages.
  Версия 1.2.24, project dependencies/extras и тела пяти locks сохранены. В locks
  обновлён только digest манифеста. Message-code guard сканирует новые пакеты.
- Обновлены карта кода, архитектура, HTTP/desktop, developer/test инструкции и описание
  сервисов. Frontend/tests/tools физически не перемещались.

Проверки:

| Проверка | Результат |
| --- | --- |
| Первый целевой набор после переноса | 127 passed, 1 Cocoa skipped |
| Boundary/DI/service/legacy targeted | 75 passed |
| Финальные новые startup/worker/CLI случаи | 16 passed |
| Полный последовательный all-run | Все 20 групп успешны, exit 0 |
| Python | 545 passed, 1 skipped, 1 прежнее предупреждение, 332.90 с по pytest |
| Сохранность test IDs | Все 510 кейсов этапа 4 сохранены без переименований; добавлено 36 (16 transport + 20 aliases) |
| Node и браузер | 74 Node и 16 browser suites на Edge прошли |
| HTTP/модели | Вся OpenAPI (17 путей), 4 модельные схемы, defaults/catalog/engine matrix совпали со снимком этапа 4 |
| Native bridge | Сигнатуры 34 публичных методов совпали; payload/error metadata проверены прежними и новыми тестами |
| Desktop startup | Реальный loopback + подменённое окно: штатное завершение и ошибка закрывают очередь/сокет, удаляют runtime.json; secondary instance фокусирует существующее окно |
| Worker CLI | Все 5 flags направляют аргументы в canonical workers; help/version не создают окно или storage |
| Python wheel | Все 211 Python-файлов побайтово совпали с source; единственный infrastructure/VERSION |
| Packaging | Импорты 71 aliases из распакованного wheel, реальный PyInstaller discovery и синтаксис обоих spec прошли |
| Dependencies | Project table и тела всех пяти locks совпали с before.zip |

Все targeted наборы пересекаются с full-run и не прибавляются к числу уникальных
кейсов. Первый целевой запуск без явного pytest config выдал также два предупреждения
о маркерах; последующие использовали -c src/backend/pyproject.toml. Это не скрытая
ошибка проверки: финальный полный прогон содержит только прежний Starlette/httpx warning.

Постоянный отчёт: [architecture/api-desktop-stage5-verification.json](architecture/api-desktop-stage5-verification.json).
Полный run: storage/test-results/runs/20261102-031244-27424/ (result.json, JUnit,
Node/browser logs и снимки). Contracts и packaging:
storage/architecture-stage5/contracts-result.json и packaging-result.json.
Wheel: storage/architecture-stage5/wheels/forma_converter-1.2.24-py3-none-any.whl;
SHA256: bf395cde03f86541ae13c1009333e513825249f602f1e327344135824a42c54d.

До переноса сохранены 533 файла в storage/architecture-stage5/before.zip и
before-sha256.json. Canonical infrastructure/storage включён; каждый файл архива
сверен с manifest, все stage4 source hashes совпали. Первоначальные baseline и CSV
не переписывались. Runtime source после старта full-run не менялся. Reset/откат,
публикация, замена установщиков или изменение пользовательских данных не выполнялись.

Ограничения: Cocoa test требует macOS и пропущен на Windows. Native окно в startup
тестах подменяется; реальные Windows WebView/Cocoa rendering и новая frozen-сборка
не проверялись. EXE/MSI/PKG, подпись, native macOS CI и installer lifecycle относятся
к этапу 9. Wheel/discovery/source/browser проверки не объявляются такими проверками.

Общий прогресс нового плана: **5 из 9 — 55,6%**. Следующий этап **6 — Frontend**:
физический перенос features/shared/styles с сохранением imports, entrypoints,
тем, языков и cleanup. В текущем поручении этап 6 не начинался.
Автоматизация не создавалась, commit/push не выполнялись.


## Этап 6 — завершён и проверен

Frontend физически приведён к целевому дереву. Entry points app.js, theme.js и
docs.js находятся в корне src/frontend, features/shared — прямые подпапки,
CSS — shared/styles. Подробности: [FRONTEND-STRUCTURE.md](FRONTEND-STRUCTURE.md).
Перенесены 58 файлов: 43 JavaScript и 15 CSS.

Изменения:

- Общие ru-messages.js и en-messages.js перенесены из features/preferences в
  shared/i18n. Shared больше не импортирует features; feature controllers используют
  общую локализацию. Ключи, параметры, тексты и сохранённые настройки не менялись.
- HTML использует /app.js, /theme.js, /docs.js и /shared/styles. Theme остаётся
  синхронным перед app module. Swagger сохраняет отдельный deferred entrypoint.
- Старые asset URLs /js/... и /styles/... получают redirect на canonical files;
  оба прежних URL каталогов переводов учтены отдельно. Query/HEAD, MIME и root guard
  проверены. Физических дубликатов JS/CSS нет; внутренние imports — канонические.
- Все CSS bytes, каскад и токены сохранены. Из JS только i18n.js получил два новых
  import paths и нормализацию окончаний строк. Остальные JS, RU/EN и assets/vendor
  перенесены побайтово. Изменение дизайна в этап не входило.
- Обновлены Node/browser fixtures, message-code guard, smoke scripts, CSS capture
  и будущие MSI проверки. Upgrade baseline поддерживает старый и новый entrypoint;
  после чистого переноса app.js может иметь прежний хеш, поэтому проверяются новое
  расположение и source hashes всего frontend. Installer actions не запускались.
- Обновлены frontend/architecture/code-map/localization/development/test инструкции.
  Первоначальная CSV-карта и baseline сохранены; карта 58 фактических переносов
  хранится отдельно. Tests/tools физически остаются для этапов 7–8.

Проверки:

| Проверка | Результат |
| --- | --- |
| Целевые Node после переноса | Все прежние 74 passed |
| Новые Node structure guards | 3 passed: imports/shared, HTML/ранняя тема, порядок CSS |
| Целевые static/API/schema проверки | 20 passed после исправления Windows separator |
| Полный последовательный all-run | Все 20 групп успешны, exit 0 |
| Python | 559 passed, 1 skipped, 1 прежнее предупреждение; 303.44 с по pytest |
| Сохранность Python IDs | Все 546 кейсов этапа 5 сохранены без переименования; добавлено 14 |
| Node | 77 passed; все 74 прежних имени сохранены, добавлены 3 |
| Browser | Все 16 suites на Edge прошли: темы/prepaint, RU/EN, lifecycle/cleanup, профили, архивы, сжатие, редакторы, shell/settings/photo/file-grid |
| HTTP/native | Полная OpenAPI (17 путей), 4 модельные схемы, defaults/catalog/engine matrix и 34 native signatures совпали со снимком этапа 5 |
| Сохранность ресурсов | Все 15 CSS, оба каталога и 9 assets/vendor файлов совпали побайтово; прочие JS кроме двух imports i18n.js также |
| Python wheel | Все 212 Python-файлов совпали с source, единственный infrastructure/VERSION; static adapter и canonical/legacy HTTP проверены из распакованного wheel |
| Packaging/scripts | Оба spec копируют всё frontend-дерево и прошли синтаксис; два MSI PS1 и четыре затронутых CJS синтаксически корректны |
| Dependencies | Pyproject и все 5 locks побайтово совпали со снимком |

Targeted проверки пересекаются с full-run и не прибавляются к уникальному числу.
Первый новый Node guard ошибочно удваивал Windows separator корня; path.resolve
исправил проверку. Первый static targeted дал 9 failed и 11 passed: StaticFiles
передавал Windows separator, нормализация исправлена до полного прогона; повтор —
20 passed. Failed JUnit static-junit.xml сохранён, успешный — static-final-junit.xml.
Первый аудит bytes остановился на CRLF i18n.js; разрешённая нормализация отражена
явно, содержимое отличается только двумя import paths. Неисполненные проверки
не отмечались успешными.

Постоянный отчёт: [architecture/frontend-stage6-verification.json](architecture/frontend-stage6-verification.json).
Полный run: storage/test-results/runs/20261102-134734-10832/ — result.json, JUnit,
Node/browser logs и снимки. Аудиты в storage/architecture-stage6/:
relocation-result.json, contracts-result.json, packaging-result.json и moves.json.
Wheel: storage/architecture-stage6/wheels/forma_converter-1.2.24-py3-none-any.whl;
SHA256: b6255648beed8e9d158038198fef5712a23569465cb811bd5770c87b470b960e.

До переноса сохранены 632 файла в storage/architecture-stage6/before.zip и
before-sha256.json, включая все frontend assets/vendor и canonical backend storage.
Все hashes архива и canonical source hashes этапа 5 проверены. Baseline и исходная
CSV не переписывались. После старта full-run runtime source и tests не менялись;
уточнение MSI upgrade-script отдельно проверено синтаксически. Reset/откат,
публикация и замена установщиков не выполнялись; пользовательские изменения сохранены.

Ограничения: Cocoa test требует macOS и пропущен на Windows; сохраняется прежний
Starlette/httpx warning. Native Windows WebView/Cocoa rendering, новые frozen
EXE/MSI/PKG, подпись, macOS CI и installer lifecycle не выполнялись — этап 9.
Source/browser/wheel и syntax checks не заменяют эти проверки. Python wheel проверяет
backend adapter, а не является новой frozen frontend/desktop сборкой.

Общий прогресс нового плана: **6 из 9 — 66,7%**. Следующий этап **7 — Tests**:
каталоги unit/integration/browser/installer, discovery/fixtures и сохранность сценариев.
В текущем поручении этап 7 не начинался. Автоматизация не создавалась,
commit/push не выполнялись.


## Этап 7 — завершён и проверен

Тесты физически организованы в unit, integration, integration/frozen, browser/support,
installer и fixtures. Карта содержит 119 переносов: 59 прежних Python test modules,
17 Node files, 2 fixture files и 41 CLI/support файл из tools. Два смешанных test
модуля разделены. Подробнее: [TEST-STRUCTURE.md](TEST-STRUCTURE.md).

Изменения:

- Root tests/conftest.py содержит только общую конфигурацию/markers/basetemp и
  collect_ignore; он не загружает приложение, Pillow или engine config. Web client
  и PNG fixture находятся в integration/conftest.py. Client создаёт отдельное
  приложение через public factory и закрывает lifespan после теста.
- Чистые model/metadata контракты находятся в unit. Storage compatibility case
  выделен в integration/test_settings_compatibility.py, API-version case —
  integration/test_release_version.py. Bodies/assertions этих функций сохранены.
- submit/wait_job/result_bytes, OCR/PDF, workbook и EXIF/ICC generators вынесены
  в fixtures. Test modules и CLI больше не импортируют helpers из conftest/test_*.py.
- 16 browser suites и 2 browser helpers перенесены в browser; общий runtime/server —
  browser/support. Исправлены root paths, imports и запуск server. Все прежние browser
  сценарии зарегистрированы ровно один раз с project-relative paths в config.
- tools/test.py явно передаёт pytest tests/unit, integration+installer либо tests.
  Node discovery работает с tests/unit/*.test.mjs. Norecursedirs исключает служебные
  tools/storage/build/dependency caches. Frozen и macOS installer CLI исключены
  collect_ignore: они не выполняются при обычном all. Source installer layout test
  остаётся частью pytest и не устанавливает MSI.
- Старые 35 Python/CJS и 6 PowerShell CLI сохранены как короткие delegates. Внутренние
  ссылки и workflows используют canonical paths. Installer guards, disposable
  ограничения и аргументы сохранены. Прочие build/packaging/diagnostics tools не
  переносились — это этап 8.
- Runtime backend/frontend bytes не менялись. В pyproject изменены только pytest
  discovery options, в 5 locks — digest manifest. Версия 1.2.24, dependencies/extras
  и тела locks сохранены. Обновлены инструкции и карта тестов.

Проверки:

| Проверка | Результат |
| --- | --- |
| Discovery с явным tests и обычный -c | 562 кейса после добавления 2 guards; frozen/installer CLI не собраны |
| Отдельный unit runner | 36 passed; unit collection также проверен с запретом app/API/native/bootstrap/heavy libraries/engines |
| Targeted integration/installer source contracts | 40 passed |
| Полный последовательный all-run | Все 20 групп успешны, exit 0 |
| Python | 561 passed, 1 skipped, 1 прежнее предупреждение; 263.57 с по pytest |
| Сохранность кейсов | Все 560 кейсов этапа 6 сопоставлены с новыми полными IDs, включая точные param IDs; пропавших нет, добавлено 2 |
| Node | 77 passed; все 77 прежних имён сохранены |
| Browser | Все 16 suites на Edge прошли из tests/browser, включая themes/RU-EN/lifecycle/editors/shell/settings/photo/file-grid |
| Вынесенные функции | AST 2 split test cases и 5 helpers/generators совпали точно |
| Python/CJS compatibility CLI | 35 обёрток передали Unicode/аргументы с пробелами и exit status инертным целям |
| PowerShell compatibility CLI | 6 обёрток распарсены и передали strings/switch параметры инертным целям; реальных installer действий нет |
| Browser support | Старый и canonical runtime дают один объект; реальные server/browser lifecycle проверены 16 suites |
| Syntax/workflows | 19 canonical CJS и 16 Python CLI прошли syntax; 3 workflow YAML разобраны parser из установленного Playwright |
| Git source visibility | Точечное !tools/build/ позволяет включить исходники в Git; Python caches и storage/build остаются ignored |
| Runtime и metadata | Backend/frontend bytes и project dependencies/version/extras сохранены; 5 lock bodies совпали с before.zip |

Targeted наборы пересекаются с full-run и не прибавляются к числу уникальных кейсов.
Case IDs после физического переноса меняются ожидаемо: полное однозначное соответствие
записано для каждого из 560 случаев, два split cases отмечены отдельно. Node имена
не переименовывались. Обычный pytest source layout test не является installer lifecycle.

Первый collect-only нашёл 560 кейсов, но дал 2 tools alias errors: pytest при -c
из другой папки обходил cwd, а не testpaths. Это не считалось успехом; добавлены явные
runner paths и norecursedirs. Старый вывод сохранён в collection.txt. Ruff выявил
забытый import io после XLSX extraction и длинную macOS CLI строку; исправлено до
full-run. Первый PowerShell probe сравнивал сериализованный SwitchParameter с bool;
проверка нормализует IsPresent, после чего forwarding подтверждён для всех 6 команд.
PyYAML отсутствовал; вместо установки зависимостей 3 YAML успешно проверены встроенным
Playwright parser. Ошибка первоначального case-map helper при делении dotted ID
исправлена прямым чтением XML classname/name; все 560 соответствий проверены.

Постоянный отчёт: [architecture/tests-stage7-verification.json](architecture/tests-stage7-verification.json).
Полный run: storage/test-results/runs/20261102-140644-25060/ (result.json, JUnit,
Node/browser logs и снимки). Отдельный unit:
storage/test-results/runs/20261102-140459-26176/ (36 passed). Целевой JUnit:
storage/architecture-stage7/targeted-junit.xml (40 passed). Там же moves.json,
case-mappings.json, audit-result.json, syntax-result.json, cli-wrappers.json,
ps-wrappers.json и финальные discovery listings.

До переноса сохранены 636 файлов в storage/architecture-stage7/before.zip и
before-sha256.json. Проверены каждый hash архива и все source hashes этапа 6.
Исторические baseline/CSV не менялись. После старта full-run source/tests/runner
не менялись; добавлялись только docs и audit artifacts. Reset/откат, публикация,
сборка или замена установщиков не выполнялись; прежние пользовательские изменения
сохранены. Вспомогательные CLI probes запускали только инертные цели.

Ограничения: Cocoa test требует macOS и пропущен на Windows; остаётся прежний
Starlette/httpx warning. Frozen conversions, новые EXE/MSI/PKG, реальное native
WebView/Cocoa rendering, подпись, macOS CI и installer lifecycle не выполнялись —
этап 9. Syntax/probes/browser/source tests не объявляются проверкой этих действий.

Общий прогресс нового плана: **7 из 9 — 77,8%**. Следующий этап **8 — Tools/docs/CI**:
физическая организация build/packaging/diagnostics с сохранением команд и ссылок.
В текущем поручении этап 8 не начинался. Автоматизация не создавалась,
commit/push не выполнялись.


## Этап 8 — завершён и проверен

Реализации tools физически разделены на build, packaging и diagnostics, включая
benchmarks. Перенесены 29 файлов. Старые commands сохранены delegates;
setup/start/test/check остаются стабильными точками входа. Подробнее:
[TOOLS-STRUCTURE.md](TOOLS-STRUCTURE.md), [каталог tools](../tools/README.md).

Изменения:

- build содержит desktop/macOS build, metadata/dependency readers и подготовку
  движков/ресурсов. Packaging содержит MSI/PKG/portable, layout, shell integration
  и MSI toolchain. Diagnostics содержит inspection/verifiers, CSS capture и benchmarks.
- 16 именованных Python helper aliases перечислены в config/tool-module-aliases.json.
  Старые tools.* и bare imports поддерживают тот же canonical object. CLI Python
  wrappers сохраняют args/exit status через runpy; CJS/Bash/PS также делегируют.
- Исправлены ROOT/resources/VERSION paths на новой глубине, direct-file bootstrap
  для absolute tools imports, PS sibling call packaging→build/prepare-webview2,
  macOS cd и canonical commands. Metadata/help работают из другой папки.
- Tests, runner, setup, workflows и текущие инструкции используют canonical paths.
  Generated dependency headers сохраняют поддерживаемые старые команды, поэтому
  ни pyproject, ни requirements inputs/locks не перегенерировались и не менялись.
- У изменённых PS сохранены исходные BOM и CRLF; macOS script использует LF.
  Нативные guards/param contracts сохранены. Top-level CLI для архивов/ресурсов/
  downloads/benchmarks не импортировались и не выполнялись ради проверки переноса.
- Обновлены каталог tools, developer/packaging/native инструкции, кодовая карта
  и описание границ. Функциональность backend/frontend и их bytes не менялись.

Проверки:

| Проверка | Результат |
| --- | --- |
| Старые/canonical metadata и sync --check | Версия 1.2.24 и dependency check прошли по обоим путям |
| Первый targeted metadata/layout/platform набор | 26 passed |
| Новые command/discovery проверки | 4 passed; metadata/packaging help работают вне project cwd |
| Отдельный unit runner | 38 passed |
| Полный последовательный all-run | Все 20 групп успешны, exit 0 |
| Python | 563 passed, 1 skipped, 1 прежнее предупреждение; 352.05 с pytest |
| Сохранность Python | Все 562 IDs этапа 7 сохранены без переименования; добавлены 2 tools command guards |
| Node | 77 passed, прежние имена сохранены |
| Browser | Все 16 suites на Edge прошли |
| Helper imports | 6 безопасных helpers проверены как bare/tools aliases на один canonical object и ROOT |
| Helper AST | Тела 11 основных функций совпали точно с before.zip |
| Python/CJS/Bash delegates | 20 Python/CJS и 1 Bash wrapper передали Unicode/args/exit 23 инертным целям |
| PowerShell delegates | Все 7 wrapper/target pairs распарсены и передали strings/switch/int params инертным целям |
| Syntax | 29 PS source scripts, 19 canonical Python CLI, 1 CJS и оба Bash scripts прошли syntax |
| Bash platform guard | Старый и новый entrypoint на Windows отказали до build/download операций; это не macOS build |
| References/CI | 61 literal command reference, 3 PS siblings, 13 tools imports разрешаются в реальные файлы; 3 workflow YAML parsed |
| Сохранность runtime/dependencies | Backend/frontend bytes, pyproject и все pip inputs/locks совпали со снимком этапа 7 |

Targeted/unit наборы пересекаются с full-run и не прибавляются к уникальному числу.
Ruff первоначально выявил отсутствующий module-level sys для прямого MSI CLI;
исправлено до успешных targeted runs. ROOT depth перепроверен на реальных metadata
CLI. Исходный macOS script имел CRLF: canonical файл нормализован в LF, затем
проверены syntax и реальный отказ немакового guard без запуска build-команд.
Ни syntax, ни inert probes не объявляются успешной native сборкой.

Постоянный отчёт: [architecture/tools-stage8-verification.json](architecture/tools-stage8-verification.json).
Полный run: storage/test-results/runs/20261102-143002-27308/ (result.json, JUnit,
Node/browser logs и снимки). Отдельный unit:
storage/test-results/runs/20261102-142924-23860/ (38 passed). Targeted JUnit:
storage/architecture-stage8/initial-junit.xml и commands-junit.xml. Там же moves.json,
audit-result.json, references-result.json, syntax-result.json, cli-wrappers.json
и ps-wrappers.json. YAML проверен parser из установленного Playwright.

До переноса сохранены 694 файла в storage/architecture-stage8/before.zip и
before-sha256.json. Проверены все hashes архива и source hashes этапа 7.
Baseline/CSV сохранены. После старта full-run исполняемые source/tests/runner не менялись. Финальный Git-аудит
дополнительно выявил общий ignore build/ для tools/build: добавлено точечное
!tools/build/ в .gitignore. Исходный файл сохранён отдельно в before-gitignore
в каталоге этапа; git check-ignore --no-index подтвердил видимость всех canonical
build source files и сохранение ignores для __pycache__/storage/build. Изменение
VCS config проверено отдельно. После открытия tools/build полный Ruff для
src/backend/tools/tests повторён и прошёл; исполняемый код не менялся.
Остальные изменения после прогона — docs/audit artifacts.
Reset/откат, commit/push, CI dispatch,
публикация и замена установщиков не выполнялись. Пользовательские изменения сохранены.

Ограничения: Cocoa test требует macOS и пропущен на Windows; прежний Starlette/httpx
warning сохраняется. Resource/engine downloads, archive creation, реальные benchmarks,
новые EXE/MSI/PKG, подпись, native Windows WebView/Cocoa, macOS CI и installer lifecycle
не запускались — они остаются этапом 9. Wrapper probes используют инертные targets;
проверка platform guard подтверждает только корректный отказ на недоступной платформе.

Общий прогресс нового плана: **8 из 9 — 88,9%**. Следующий этап **9 — итоговые
проверки и native сборки Windows/macOS**, включая доступный installer lifecycle,
совместимость данных и явную фиксацию недоступных платформ/внешних действий.
При snapshot этапа 9 обязательно включать tools/build как исходники: исключать
следует storage/build и реальные generated folders, а не любое имя build.
В текущем поручении этап 9 не начинался. Автоматизация не создавалась.


## Этап 9 — журнал работы (исторические checkpoints)

Снимок этапа 8: storage/architecture-stage9/before.zip и before-sha256.json;
canonical tools/build включён. Старые release/desktop и portable ZIP скопированы
в before-release этого каталога до новой сборки. Windows build запущен один,
exec session78639, log windows-build.log. Публичный MSI не заменяется: новый MSI
собирать StageOnly и проверять отдельно. Installer lifecycle — только TestMode.

Для macOS используется прежнее явное разрешение пользователя на отправку
исходников в refactor/forma-1.2.24 и запуск native CI в VadimSokolovGit/forma-converter.
Remote head проверен: 1adfe3033efd7ffe622cf2021bc898ea50fe8c64. Подготовлен отдельный
structure-native workflow на push этой ветки: arm64/Intel, universal PKG и установка
на disposable runners; результат только draft structure-ci-RUNID. Publish job
удалён из этого проверочного workflow, старый опубликованный релиз не меняется.
Следующий шаг: validate workflow, snapshot commit без изменения пользовательского
index/branch, обычный fast-forward push; затем Windows frozen проверки/MSI TestMode
и мониторинг native CI. Этап пока не завершён, прогресс остаётся 8/9.


Продолжение этапа 9: Windows исходная сборка завершена, portable ZIP 588258016 bytes.
Первый frozen smoke_reliability не прошёл: отсутствовал legacy app.input_progress.
Failed log/results сохранены отдельно. В оба spec добавлен collect_submodules для
всех app/forma_desktop. Исправленный Windows bundle пересобирается без повторной
упаковки ZIP до проверки: exec session61291, windows-rebuild.log.
Восемь sequential frozen checks подготовлены в storage/run-stage9-frozen.py;
изоляция автосохранения — storage/run-frozen-isolated.py, profiles/results только
в storage. Прежние docs/reports скопированы в before-reports при первом smoke-run.

Первый native CI 41439719787 (797ddaa) упал на Apple Silicon: старый sys.path tools
в macOS spec затенял PyPI packaging папкой tools/packaging. Убрана вставка tools,
добавлен root/canonical mac_info import; новый regression test прошёл (3 tools cases).
CI commit6119376 затем дополнен legacy package inclusion; актуальный commit
357dca1b9edfe8ff9583ac7657a9a6f36d1ba9ca отправлен fast-forward в разрешённую ветку.
Актуальные runs: native 41440851004, Windows checks 41440851001. Предыдущие попытки
не считать успешными; новый native workflow не публикует и не заменяет старый PKG.
Пользовательские index и branch не менялись: commits создавались отдельным GIT_INDEX_FILE
и commit-tree. После Windows rebuild — frozen проверки, StageOnly MSI/TestMode
lifecycle, финальный all-run и native CI monitoring. Этап остаётся 8/9.

Checkpoint этапа 9: исправленный Windows EXE собран; 212 собственных модулей
совпали с исходниками по bytecode, 69 frontend файлов — побайтово. Все 8 frozen
smoke и 4 live API сценария прошли. Реальный WebView2 загрузил UI, canonical
module graph и pywebview bridge; проверен RU/EN roundtrip. Profiles/results всех
новых smoke находятся внутри storage. Native CI 41440851004 завершился успешно:
обе архитектуры, universal PKG и установка на arm64/Intel. PKG 1416899216 bytes,
SHA256 127166d1825b9b2d889d42e5059b151d95dde23f07026251ab28f250ba401c94,
только private draft structure-ci-41440851004. Developer ID/notarization не выполнялись.

Windows source CI 41440851001 выявил гонку ожидания в scan browser test: Undo
disabled во время загрузки ошибочно принимался за завершённый undo. Ожидание
теперь требует доступного Redo; проверка точных пикселей сохранена. Переключение
файлов также ждёт завершения загрузки. Targeted test прошёл с настоящим OCR.
Промежуточные неуспешные sandbox/readiness и hidden-button ожидания сохранены,
не засчитаны как pass. Runtime/backend/frontend этой поправкой не менялись.
Commit 4a98af9390a43c1dec14386a42da5f92850fa587 отправлен fast-forward;
source CI 41444682508 и native CI 41444682590 выполняются.
Идёт local all-run storage/test-results/runs/20261102-152619-10712.
Далее: StageOnly MSI, изолированный TestMode lifecycle/upgrade, окончательный
portable ZIP, итоговые hashes/отчёты. Этап пока не завершён, 8/9.

Checkpoint 3 ноября: source coverage завершено: 564 Python passed, 1 Cocoa skipped,
77 Node passed, Ruff/dependency check passed, все 16 browser suites прошли.
Первый local all-run остановился перед Playwright из-за отсутствующего NODE_PATH;
Python/Node из него сохранены, browser/browser-extended выполнены отдельно с
правильным NODE_PATH. Папки runs: 20261102-152619-10712 (source),
20261102-153223-25116 (13 browser), 20261102-153515-4172 (3 extended).
Все 564 case IDs этапа 8 сохранены, добавлен только macOS spec guard.
Source CI 41444682508 и все шесть jobs native CI 41444682590 завершились success.
Обычные Windows release jobs в source CI skipped по настройке; они не объявляются
успешной MSI-проверкой. Последний universal PKG: 1416887370 bytes, SHA256
1c12b8f6e4871ae145fd3f42811a852814a209c9f6326c84ea418979cbcfe837;
private draft structure-ci-41444682590, установка на arm64/Intel прошла.

StageOnly release MSI создан в storage/build/msi/package-release, 800461256 bytes.
Первая тихая попытка WiX прервана для диагностики; verbose повтор показал CAB
smartcab и завершился exit 0. Это не дополнительный успешный build/test.
TestMode MSI отдельным именем Forma-Test-1.2.24-structure-stage9-x64.msi собран.
Перед запуском проверено отсутствие зарегистрированного TestMode product.
Текущий isolated lifecycle: exec session78470, msi-lifecycle.log; новая test папка
storage/msi-test/da3c9839, base install exit 0. Прежние reports не засчитывать:
актуальность определяется текущими mtimes/target; старые сохранены в before-reports.
Далее lifecycle, package/payload/shell read-only проверки, ZIP и финальные отчёты.
Статус этапа 9 пока in progress, общий прогресс остаётся 8/9.

## Этап 9 — завершён 3 ноября 2026

Все предусмотренные проверки выполнены в доступном окружении; ограничения ниже
не объявляются успешными проверками. Runtime/backend/frontend и зависимости
сохранены относительно снимка этапа 8; исправлены сборочные spec и ожидания теста.
Source: 564 Python passed, 1 Cocoa skipped на Windows, 77 Node passed, 16 browser
suites passed, Ruff и dependency metadata passed. Все 564 прежних Python case IDs
сохранены; добавлен один guard для packaging namespace в macOS spec.

Исправленный Windows EXE: 212 собственных модулей/69 frontend files совпали с
исходниками; 8 frozen suites, 4 live API suites и реальный WebView2/bridge прошли.
StageOnly MSI собран. Все шесть TestMode lifecycle стадий прошли: base, components,
repair, upgrade, reject-downgrade (ожидаемый 1603), remove. User sentinel сохранился;
пользовательская установленная копия не изменилась. Payload File/MsiFileHash/Media
таблицы release/test MSI совпали: 3615 rows/3252 hashes/6 embedded cabinets.
Offline WebView2 hash и shell/OpenWith интеграция проверены read-only.
Portable ZIP пересоздан из исправленного bundle: 3614 файла, все CRC проверены,
EXE/frontend bytes совпали. Первоначальный ZIP с отсутствовавшим legacy module
не оставлен в качестве финального результата.

Финальные кандидаты (старые опубликованные установщики не заменялись):

- Windows: release/installers/structure-20261103/Forma-Setup-1.2.24-x64.msi,
  800461256 bytes, SHA256 b8ffa64233ebfcd8f7aba1d30a6eaafe09a3603f97ec7ae584e109ed9431d694.
- Portable: release/Forma-Windows-x64.zip, 588260964 bytes; SHA256 в машинном отчёте.
- macOS: private draft structure-ci-41444682590, universal PKG 1416887370 bytes,
  SHA256 1c12b8f6e4871ae145fd3f42811a852814a209c9f6326c84ea418979cbcfe837.
  Native CI 41444682590: все 6 jobs success, установка на arm64/Intel прошла,
  platform Python suite 27 passed на каждой архитектуре. Source CI 41444682508 success.
  Windows release jobs этого source CI skipped; они не засчитываются как MSI pass.

Ограничения: Windows installer lifecycle выполнялся на текущем host в TestMode,
без отдельной чистой VM/Sandbox. Upgrade fixture проверяет механизм обновления;
отдельная миграция со старого релиза этим прогоном не проверялась. Windows
Authenticode, macOS Developer ID и Apple notarization не выполнялись; macOS
подпись ad-hoc. Прежнее Starlette/httpx warning и msilib deprecation в packaging
diagnostics сохраняются. Публичного релиза новых кандидатов не было.

Evidence: storage/architecture-stage9 и docs/reports/1.2.24; окончательные числа,
hashes и ограничения — [architecture/final-stage9-verification.json](architecture/final-stage9-verification.json).
Неуспешные начальные попытки и checkpoints выше сохранены как история, не как
финальные результаты. Сборки/тесты не перекрывались локально; пользовательские
branch/HEAD/index сохранены. Автоматизация не создавалась, прежняя forma не возобновлялась.

Общий прогресс нового плана: **9/9 — 100% [██████████]**.
Последний сообщённый порог прогресса: **100%**. Следующего незавершённого этапа нет.
