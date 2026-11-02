# API и desktop после этапа 5

HTTP-реализации находятся в src/backend/api, native-адаптеры — в
src/backend/desktop. Оба используют общий конвейер services и domain.
Конкретные движки, хранилища и inspection port связывает bootstrap.py.

```text
src/backend/
  api/
    main.py             create_app, lifespan, cleanup и static frontend
    web.py, __main__.py  web CLI и python -m api
    jobs.py, files.py    задания, результаты и previews
    uploads.py          HTTP upload, inspection и список листов
    editors.py          HTTP изображения и сканы
    archives.py         просмотр архивов
    presets.py          профили
    capabilities.py     каталог форматов и /docs
    dependencies.py     доступ к сервисам и имя загрузки
    errors.py           detail/error_info и HTTP-коды
    middleware.py       loopback policy, Origin/Host и security headers
    responses.py        освобождение download pins при завершении ответа
  desktop/
    launcher.py         startup, logging, worker flags и shutdown
    __main__.py         python -m desktop
    window.py           pywebview, диалоги и ожидание конвертаций
    server.py           Uvicorn на свободном 127.0.0.1-порту
    instance.py         single instance и фокус существующего окна
    bridge.py           JS bridge с ok/value/error/error_info
    inputs.py           native file grants, leases и локальные загрузки
    results.py          сохранение результатов и native-настройки
    shell_intake.py     очередь запросов Explorer/Finder
    macos_services.py   native Finder service
  run.py                стабильный web script launcher
  desktop.py            стабильный native script launcher
```

## Создание приложения и запуск

api.main.create_app(*, store_factory=None) возвращает независимое FastAPI-приложение.
По умолчанию оно использует bootstrap.JobStore; явный factory позволяет передать
собранную очередь. Сам вызов factory не создаёт очередь: lifespan вызывает
store_factory(DATA_DIR), связывает state.store/features/presets и запускает cleaner.
Shutdown закрывает очередь даже при исключении. Desktop launcher после настройки
окружения вызывает публичную create_app и передаёт результат LocalServer.
Desktop-функции не используют HTTP handlers как внутренний API сценариев.

Старые команды из корня проекта остаются:

```powershell
.venv/Scripts/python.exe src/backend/run.py --no-browser
.venv/Scripts/python.exe src/backend/desktop.py --data-dir storage/desktop-check
```

После editable install пакета доступны также python -m api и python -m desktop.
Их аргументы совпадают со старыми командами; --version и --help не создают окно
или хранилище. Пять frozen worker flags сохранены и направлены в infrastructure.workers.
Повторный desktop запуск фокусирует существующий экземпляр.

## Совместимость и оставшиеся адаптеры

app.main, 11 app.api.* и 8 forma_desktop.* — module aliases на канонические
реализации. Всего в config/backend-module-aliases.json теперь 71 запись.
Старые package __init__ сохраняют shim-пути: подмена всего __path__ могла бы
загрузить исходник под двумя именами. Legacy и canonical imports дают один объект,
поэтому mutable state и monkeypatch не расходятся. Скрипты run.py/desktop.py
делегируют каноническим launchers; desktop package экспортирует прежние helpers.

Тонкие app.errors, app.filenames, app.job_preparation, app.formats и app.local_files
сохранены как совместимые фасады из этапов 2–4. API/native используют их для прежних
типов ошибок, текстов, HTTP status и точек подмены discovery. Они не содержат второго
конвейера; общие проверки остаются в services/domain. Это намеренные compatibility
imports, а не оставшиеся реализации HTTP/native модулей. Runtime config, версия,
worker dispatch и низкоуровневые OS-операции native-оболочки остаются адаптерными
зависимостями; backend бизнес-сервисы не импортируют transport.

Маршруты не импортируют конкретные движки или файловые repository. InspectionService
получает FileInspector port из bootstrap; API и native вызывают через него определение
формата и чтение листов XLSX. Проверка originals для сравнения идёт через
LocalInputsService. Upload streaming, HTTP download response и native file grants
остаются ответственностью соответствующего transport-адаптера.

## Проверки и упаковка

Полные OpenAPI, четыре модельные схемы, defaults/catalog/engine matrix и сигнатуры
34 публичных native-методов совпали с рабочим снимком этапа 4. Коды создания,
ошибки, URL и bridge payload сохранены. Новые проверки покрывают DI factory,
CLI help/version без UI, реальный loopback при штатном/ошибочном desktop startup,
закрытие очереди и сокета, удаление runtime.json, secondary instance, пять worker
режимов и inspection через fake port. Окно в startup-тесте подменяется.

Setuptools и оба PyInstaller spec включают api/desktop. Свежий Python wheel содержит
211 Python-файлов, побайтово совпадающих с source, и единственный infrastructure/VERSION.
Импорты 71 aliases и реальный PyInstaller discovery проверены также из распакованного
wheel. Project dependencies/extras/version и тела пяти locks сохранены;
обновлён только digest pyproject. Ни один установщик не заменялся.

Исходный снимок: storage/architecture-stage5/before.zip и before-sha256.json.
Canonical infrastructure/storage включён и проверен. Контракты и упаковка:
storage/architecture-stage5/contracts-result.json и packaging-result.json.
Итоговые числа полного прогона фиксируются в [плане](STRUCTURE-MIGRATION-PLAN.md)
и [машинном отчёте](architecture/api-desktop-stage5-verification.json).

Реальные окна Windows WebView/Cocoa, frozen EXE/MSI/PKG, native macOS CI, подпись
и installer lifecycle относятся к этапу 9. Windows source-проверки и импорт wheel
не объявляются такой проверкой; Cocoa test на Windows пропускается.

Итог полного последовательного прогона: все 20 групп успешны — 545 Python passed,
1 Cocoa skipped, 74 Node и 16 browser suites. Все 510 сценариев этапа 4 сохранены,
добавлено 36 (16 transport/startup + 20 aliases). Targeted наборы пересекаются с full-run.

На этапе 6 в api/frontend.py добавлен FrontendFiles: старые /js и /styles URLs
перенаправляются на новое дерево frontend. Factory использует этот StaticFiles
адаптер; OpenAPI и native bridge не меняются. Подробнее: [frontend](FRONTEND-STRUCTURE.md).
Числа проверки этапа 5 выше являются историческими.
