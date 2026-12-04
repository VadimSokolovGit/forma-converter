# Архитектура Forma

Forma использует один конвейер конвертации для браузера и локального desktop-приложения.
Канонические модели и чистые правила теперь находятся в [domain](DOMAIN.md);
старые app-модули переэкспортируют их для совместимости. Конкретные движки, процессы
и хранение выделены в [infrastructure](INFRASTRUCTURE.md), прикладные сценарии —
в [services](SERVICES.md). HTTP/native — в [api и desktop](API-DESKTOP.md). Конкретные зависимости собирает backend/bootstrap.py.
Полный переход к слоям
описан в [плане структуры](STRUCTURE-MIGRATION-PLAN.md).
Веб передаёт загруженные файлы через HTTP. Desktop добавляет проверенные локальные
пути через нативный мост, запускает тот же API на loopback и показывает общий frontend
в pywebview. Обработчики форматов не зависят от способа выбора файла.

## Путь задания

1. `src/frontend/app.js` явно создаёт контроллеры features и shared; startApp/stopApp
   управляют временем жизни обработчиков, подписок и опроса заданий.
2. HTTP-маршруты `api/` или `desktop/inputs.py` принимают запрос.
   Их собственные правила доступа, загрузки и лимитов остаются в адаптерах.
3. `services/job_preparation.py` проверяет операцию, направления, параметры и доступность
   движков до создания задания. `domain/settings.py` содержит семейства пользовательских
   настроек; Options сохраняет плоский контракт старого API и профилей.
4. `domain/input_files.py` связывает индивидуальные параметры с постоянными ID файлов.
   `domain/execution_plan.py` хранит производные бюджеты отдельно от сохраняемых настроек.
5. `bootstrap.py:JobStore(root)` собирает repository, scheduler, pipeline и downloads.
   `services/jobs.py:JobStore` получает ports, управляет submit/retry/cancel, не создаёт IO.
   Канонические services не импортируют bootstrap/infrastructure/app/API/desktop.
   `domain/job_status.py` задаёт статусы и допустимые переходы, отмена защищена от гонок.
6. `services/job_execution.py` управляет pipeline через ports;
   `infrastructure/processes/conversion.py` выбирает обработчик,
   запускают изолированный worker, передают прогресс и выполняют отмену дерева процессов.
   Движки изображений, PDF/OCR, Office, таблиц, медиа, архивов, markup и книг находятся
   в `infrastructure/engines/converters/`; entrypoints — `infrastructure/workers/`.
   Старые app.*_worker и frozen flags сохранены адаптерами.
7. Результаты/ошибки фиксируются в истории. Частичный успех сохраняет готовые выходы.
   `JobStore.retry` выбирает входы по ID, делает глубокую копию и через legacy_options
   пересчитывает плоский запрос и производный план для нового задания.
   option_selection.py оставлен для проверки прежнего позиционного контракта;
   действующий конвейер использует постоянные ID из domain/input_files.py.
8. JobDownloads и preview контролируют активные чтения. TemporaryFiles и leases
   защищают используемые временные файлы от очистки; исходные локальные файлы сохраняются.

## Границы модулей

| Область | Ответственность |
| --- | --- |
| api/main.py | FastAPI factory, lifecycle, middleware, регистрация routers, static frontend |
| api/ | HTTP-адаптеры jobs/files/editors/archives/presets/capabilities/uploads |
| services/jobs.py, job_execution.py, job_preparation.py | Сценарии создания, выполнения, повтора и отмены |
| services/presets.py, editors.py, archives.py, previews.py | Общие сценарии профилей, редакторов, архивов и предпросмотра |
| bootstrap.py | Concrete wiring и старые конструкторы; app/* — совместимые adapters/aliases |
| domain/settings.py, input_files.py, execution_plan.py | Канонические настройки, ID и производный план; app/* — совместимые экспорты |
| infrastructure/storage/ | История/профили, выдача, временные файлы, leases и очистка |
| infrastructure/engines/, processes/, workers/ | Конвертация, процессы, отмена, ресурсы и изолированные entrypoints |
| services/ports.py | Интерфейсы IO/clock/engine/repository/executor/cancellation |
| desktop/ | Окно, loopback server, single instance, проверка путей, сохранение, shell/Finder |
| frontend/features/ | Контроллеры отдельных функций интерфейса |
| frontend/shared/ | HTTP, bridge, i18n, lifecycle, карточки, previews и job watcher |
| frontend/shared/styles/ | app.css, tokens.css и компоненты без старых слоёв переопределений |

## Ошибки, язык и совместимость

Коды и параметры сообщений передаются вместе с прежними текстовыми полями.
`errors.py`, `notices.py`, `failure_categories.py` и `failure.py` формируют стабильные
категории, действия и metadata. Frontend декодирует их в shared/server-errors.js,
переводит по ключам shared/i18n.js и каталогам features/preferences. Имена файлов,
профилей и пользовательский текст не переводятся. Язык меняется без перезагрузки
и потери черновиков редакторов. Старые история, профили, Options и raw-ошибки
поддерживаются адаптерами; новые поля не требуют удаления пользовательских данных.

## Сборка и проверки

Одна версия — `infrastructure/VERSION`; зависимости — backend/pyproject.toml. Windows и macOS
имеют отдельные locks и нативные PyInstaller spec. Windows выпускается автономным MSI
из deploy/msi; build-installer.ps1 вызывает build-msi.ps1. Старый Forma.iss оставлен
как legacy-описание, действующая команда сборки не использует ISCC.
Calibre добавляется в bundle как данные: его собственный Python/DLL нельзя смешивать
с ABI основного приложения. Отдельные компоненты MSI содержат свои движки и ресурсы.

Проверки исходников выполняет tools/test.py; установщики проверяются отдельно в
доступной изолированной системе после сборки. Реальные macOS Cocoa/WebView и signing
не подтверждаются тестами на Windows. Подробнее: [тесты](TESTING.md),
[зависимости](DEPENDENCIES.md), [карта кода](CODE-MAP.md),
[frontend](FRONTEND-STRUCTURE.md), [очередь](JOB-LIFECYCLE.md),
[HTTP](HTTP-API-STRUCTURE.md), [локализация](LOCALIZATION.md).
