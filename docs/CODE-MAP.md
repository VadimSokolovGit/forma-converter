# Карта проекта

Структурная миграция завершена: 9/9 этапов. Сборки и границы проверки описаны в
[итоговом отчёте](VERIFICATION-STRUCTURE-1.2.24.md).

```text
Код проекта/
├── src/
│   ├── backend/
│   │   ├── run.py                 запуск веб-сервера
│   │   ├── desktop.py             совместимый native script launcher
│   │   ├── pyproject.toml         зависимости и конфигурация Python
│   │   ├── domain/                канонические модели, настройки, статусы, чистые правила
│   │   ├── infrastructure/        движки, процессы, workers, редакторы и хранение
│   │   │   ├── engines/           capabilities, конвертеры, OCR и архивы
│   │   │   ├── processes/         runner, scheduler, execution, ресурсы и timeout
│   │   │   ├── storage/           история, профили, downloads и temporary leases
│   │   │   ├── workers/           канонические изолированные entrypoints
│   │   │   └── VERSION            единственная версия приложения
│   │   ├── services/               задания, подготовка, прогресс, профили, редакторы и архивы
│   │   │   └── ports.py            контракты IO/clock/engine/repository/cancellation
│   │   ├── bootstrap.py            создание и связывание concrete dependencies
│   │   ├── api/                    HTTP routes, factory и web launcher
│   │   ├── desktop/                окно, bridge, loopback, shell/Finder и launcher
│   │   ├── app/
│   │   │   ├── api/               совместимые aliases канонического api
│   │   │   ├── converters/        совместимые aliases infrastructure engines
│   │   │   ├── jobs.py            alias composition-root конструктора JobStore
│   │   │   ├── job_*.py           совместимые adapters/aliases services и infrastructure
│   │   │   ├── settings.py        совместимый экспорт domain.settings
│   │   │   ├── input_files.py     совместимый экспорт domain.input_files
│   │   │   ├── execution_plan.py  совместимый экспорт domain.execution_plan
│   │   │   └── temporary_files.py совместимый alias storage adapter
│   │   ├── forma_desktop/         совместимые aliases канонического desktop
│   │   └── resources/             лицензии, OCR-модели, исходники движков
│   └── frontend/
│       ├── index.html             общий интерфейс веба и десктопа
│       ├── app.js                 явная сборка контроллеров
│       ├── theme.js, docs.js      ранняя тема и Swagger
│       ├── features/           функции приложения
│       ├── shared/             общие сервисы и UI
│       ├── shared/styles/         tokens.css, app.css, components/
│       └── assets/                изображения, значки и шрифты
├── tests/                         unit, integration/frozen, browser/support, installer, fixtures
├── tools/                         build/, packaging/, diagnostics/ и стабильные commands
├── config/                        каталог тестов, Playwright lock, версии внешних toolchains
├── requirements/                  производные pip-входы и платформенные locks
├── deploy/                        Windows/macOS spec, MSI и legacy installer описание
├── .github/workflows/              обычные проверки и отдельные release jobs
├── docs/                          инструкции, контракты и план рефакторинга
├── storage/                       рабочие данные, движки, cache, журналы тестов и сборок
└── release/                       локальные результаты desktop/portable/package сборки
```

storage, release, .venv и загруженные тяжёлые ресурсы не являются исходниками.
История/настройки установленного приложения находятся в пользовательском хранилище,
результаты автосохранения — в выбранной пользователем папке (по умолчанию Downloads/Forma).
Очистка сборочной папки не должна затрагивать пользовательские данные.

## Frontend по функциям

| Папка features/ | Содержимое |
| --- | --- |
| conversion | Выбор файлов/формата, параметры, предупреждения и запуск |
| compression | Сжатие и ограничения итогового размера |
| archives | Просмотр, поиск и выбор элементов архива |
| images | Изображение, сканы, обработка и черновики редактора |
| pdf | Страницы PDF, порядок, повороты, выбор и OCR |
| history | Задания, статусы, действия с результатами и история |
| profiles | Готовые/пользовательские профили и совместимость |
| preferences | Язык, каталоги ключей и подписи темы |
| settings | Каталог форматов/движков, вкладки и desktop-настройки |

shared содержит api/desktop, file-card/settings/rotation/inspection, previews/queue,
job-watcher, lifecycle, i18n/server-errors, input-progress, shell-intake и UI-утилиты.
Импорты features/shared не монтируют DOM и не запускают опрос; экземпляры создаёт app.js.
CSS-компоненты: base, controls, converter, files, jobs, compression, archives, images,
pdf, dialogs, settings, shell. Их переменные определены в tokens.css.

Прикладные сценарии: [SERVICES.md](SERVICES.md). Legacy constructors живут в bootstrap,
чистые services получают ports без создания конкретных зависимостей.

## Где вносить изменение

| Изменение | Основные точки |
| --- | --- |
| Новый HTTP endpoint | api/<функция>.py; router регистрируется в api/main.py |
| Новое направление | domain/formats.py, infrastructure/engines/converters/, capabilities.py |
| Новая пользовательская настройка | domain/settings.py, совместимость Options, профиль, feature UI |
| Индивидуальная настройка файла | domain/input_files.py и shared/file-settings.js; ID сохраняется при reorder/retry |
| Производный лимит | domain/execution_plan.py и планировщик; не сохранять как пользовательский параметр |
| Новый desktop вызов | desktop/bridge.py + inputs/results и shared/desktop.js |
| Ошибка/перевод | backend code/parameters + server-errors.js + RU/EN каталоги |
| Очередь/отмена | services/jobs.py, job_execution.py; domain/job_status.py и infrastructure/processes/job_scheduler.py; проверить восстановление и гонки |
| Временный файл | TemporaryFiles/workspace lease, проверка освобождения и повторного запуска |
| Зависимость/версия | pyproject.toml / infrastructure/VERSION; см. DEPENDENCIES.md |
| Проверка/CI | tools/test.py, config/test-suites.json, tests и workflows |

Подробные правила расширения: [DEVELOPMENT.md](DEVELOPMENT.md).
Каталог команд по назначению: [tools/README.md](../tools/README.md).

HTTP/native: [API-DESKTOP.md](API-DESKTOP.md).

Физическая организация проверок: [TEST-STRUCTURE.md](TEST-STRUCTURE.md).

Канонические инструменты и compatibility delegates: [TOOLS-STRUCTURE.md](TOOLS-STRUCTURE.md).
