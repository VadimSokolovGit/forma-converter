# Архитектура Forma

Forma использует один конвейер конвертации для браузера и локального desktop-приложения.
Веб передаёт загруженные файлы через HTTP. Desktop добавляет проверенные локальные
пути через нативный мост, запускает тот же API на loopback и показывает общий frontend
в pywebview. Обработчики форматов не зависят от способа выбора файла.

## Путь задания

1. `src/frontend/js/app.js` явно создаёт контроллеры features и shared; startApp/stopApp
   управляют временем жизни обработчиков, подписок и опроса заданий.
2. HTTP-маршруты `app/api/` или `forma_desktop/inputs.py` принимают запрос.
   Их собственные правила доступа, загрузки и лимитов остаются в адаптерах.
3. `app/job_preparation.py` проверяет операцию, направления, параметры и доступность
   движков до создания задания. `settings.py` содержит семейства пользовательских
   настроек; Options сохраняет плоский контракт старого API и профилей.
4. `input_files.py` связывает индивидуальные параметры с постоянными ID файлов.
   `execution_plan.py` хранит производные бюджеты отдельно от сохраняемых настроек.
5. `jobs.py:JobStore` собирает JobHistory, JobScheduler, JobExecution и JobDownloads.
   Это композиция компонентов; каждый компонент получает явные зависимости.
   `job_status.py` задаёт статусы и допустимые переходы, отмена защищена от гонок.
6. `job_execution.py`, `execution.py` и `converters/worker.py` выбирают обработчик,
   запускают изолированный worker, передают прогресс и выполняют отмену дерева процессов.
   Движки изображений, PDF/OCR, Office, таблиц, медиа, архивов, markup и книг находятся
   в `converters/`; тяжёлые процессы имеют отдельные *_worker.py точки входа.
7. Результаты/ошибки фиксируются в истории. Частичный успех сохраняет готовые выходы.
   `JobStore.retry` выбирает входы по ID, делает глубокую копию и через legacy_options
   пересчитывает плоский запрос и производный план для нового задания.
   option_selection.py оставлен для проверки прежнего позиционного контракта;
   действующий конвейер использует постоянные ID из input_files.py.
8. JobDownloads и preview контролируют активные чтения. TemporaryFiles и leases
   защищают используемые временные файлы от очистки; исходные локальные файлы сохраняются.

## Границы модулей

| Область | Ответственность |
| --- | --- |
| app/main.py | FastAPI factory, lifecycle, middleware, регистрация routers, static frontend |
| app/api/ | HTTP-адаптеры jobs/files/editors/archives/presets/capabilities/uploads |
| app/job_* | История, планирование, выполнение, выдача результатов |
| app/settings.py, input_files.py, execution_plan.py | Пользовательские настройки, ID и производный план |
| app/temporary_files.py | Временные редакторские файлы, leases, очистка после перезапуска |
| app/converters/ | Конвертация и взаимодействие с внешними движками |
| forma_desktop/ | Окно, loopback server, single instance, проверка путей, сохранение, shell/Finder |
| frontend/js/features/ | Контроллеры отдельных функций интерфейса |
| frontend/js/shared/ | HTTP, bridge, i18n, lifecycle, карточки, previews и job watcher |
| frontend/styles/ | app.css, tokens.css и компоненты без старых слоёв переопределений |

## Ошибки, язык и совместимость

Коды и параметры сообщений передаются вместе с прежними текстовыми полями.
`errors.py`, `notices.py`, `failure_categories.py` и `failure.py` формируют стабильные
категории, действия и metadata. Frontend декодирует их в shared/server-errors.js,
переводит по ключам shared/i18n.js и каталогам features/preferences. Имена файлов,
профилей и пользовательский текст не переводятся. Язык меняется без перезагрузки
и потери черновиков редакторов. Старые история, профили, Options и raw-ошибки
поддерживаются адаптерами; новые поля не требуют удаления пользовательских данных.

## Сборка и проверки

Одна версия — `app/VERSION`; зависимости — backend/pyproject.toml. Windows и macOS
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
