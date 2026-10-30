# Карта проекта

```text
Код проекта/
├── src/
│   ├── backend/
│   │   ├── run.py                 запуск веб-сервера
│   │   ├── desktop.py             desktop и режимы worker
│   │   ├── pyproject.toml         зависимости и конфигурация Python
│   │   ├── app/
│   │   │   ├── api/               HTTP-маршруты и адаптеры ошибок
│   │   │   ├── converters/        обработчики форматов и движков
│   │   │   ├── jobs.py            фасад компонентов очереди
│   │   │   ├── job_*.py           история, scheduler, execution, downloads, статусы
│   │   │   ├── settings.py        семейства параметров и старый Options
│   │   │   ├── input_files.py     постоянные ID и параметры файлов
│   │   │   ├── execution_plan.py  производные бюджеты выполнения
│   │   │   ├── temporary_files.py leases и безопасная очистка
│   │   │   └── VERSION            единственная версия приложения
│   │   ├── forma_desktop/         мост, окно, локальные файлы, shell/Finder
│   │   └── resources/             лицензии, OCR-модели, исходники движков
│   └── frontend/
│       ├── index.html             общий интерфейс веба и десктопа
│       ├── js/app.js              явная сборка контроллеров
│       ├── js/features/           функции приложения
│       ├── js/shared/             общие сервисы и UI
│       ├── styles/                tokens.css, app.css, components/
│       └── assets/                изображения, значки и шрифты
├── tests/                         pytest и Node unit/integration контракты
├── tools/                         команды разработки, проверок, сборки и диагностики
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

## Где вносить изменение

| Изменение | Основные точки |
| --- | --- |
| Новый HTTP endpoint | app/api/<функция>.py; router регистрируется в main.py |
| Новое направление | app/formats.py, converters/<семейство>.py, доступность движка |
| Новая пользовательская настройка | settings.py, совместимость Options, профиль, feature UI |
| Индивидуальная настройка файла | input_files.py и shared/file-settings.js; ID сохраняется при reorder/retry |
| Производный лимит | execution_plan.py и планировщик; не сохранять как пользовательский параметр |
| Новый desktop вызов | forma_desktop/bridge.py + inputs/results и shared/desktop.js |
| Ошибка/перевод | backend code/parameters + server-errors.js + RU/EN каталоги |
| Очередь/отмена | job_status/scheduler/execution; проверить восстановление и гонки |
| Временный файл | TemporaryFiles/workspace lease, проверка освобождения и повторного запуска |
| Зависимость/версия | pyproject.toml / app/VERSION; см. DEPENDENCIES.md |
| Проверка/CI | tools/test.py, config/test-suites.json, tests и workflows |

Подробные правила расширения: [DEVELOPMENT.md](DEVELOPMENT.md).
Каталог команд по назначению: [tools/README.md](../tools/README.md).
