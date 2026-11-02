# Services и сборка приложения

Этап 4 [плана структуры](STRUCTURE-MIGRATION-PLAN.md) выделяет прикладные сценарии
в src/backend/services. Здесь нет импортов app, infrastructure, bootstrap,
HTTP/native адаптеров, файловых библиотек, процессов и системных часов.
Разрешены domain, собственные сервисы/порты и чистые средства Python; стандартный
logging используется только для диагностики через настроенные внешним кодом handlers.

| Модуль | Ответственность |
| --- | --- |
| jobs | Создание, локальная отправка, повтор выбранных файлов, отмена и facade очереди |
| job_execution | Конвертация, прогресс, частичный успех, публикация, завершение и autosave callback |
| input_progress | Обновление состояния входов и throttling через переданные часы/repository |
| job_preparation | Проверки запроса, настроек, файлов, операций и доступности движков |
| inspection | Определение формата и список листов через FileInspector port (этап 5) |
| local_inputs | Допуск оригиналов по fingerprint, памяти и месту через resource port |
| presets | Нормализация, уникальность/лимит, выдача ID и запись/удаление профиля в одной транзакции |
| editors | Общий сценарий изображений и сканов, включая data URL и параметры |
| archives | Сценарий просмотра архива через reader port |
| previews | Предпросмотр через единый renderer/cache port |
| capabilities | Каталог направлений и возможностей по domain-матрице и discovery port |
| errors | Причины отклонения запроса без HTTP status_code |
| application | Явный набор ApplicationServices для web/native адаптеров |
| ports | Контракты repository, FS, clock, engine, execution/cancel, queue, editor и profile IO |

На этапе 4 services содержал 14 Python-файлов с __init__.py; на этапе 5
добавлен inspection.py — теперь 15. Domain дополнен
operation_rules, conversion_results и scan_inputs: 21 файл. Infrastructure
содержит 58 файлов; новый runtime.py реализует файловые операции, часы и ID.

## Где создаются зависимости

src/backend/bootstrap.py — единственное место сборки конкретных компонентов
прикладного конвейера. Он связывает хранилище истории, downloads/pins, scheduler,
engine/cancellation/merge ports, часы, FS и temporary leases. После связывания
callbacks явно выполняются восстановление истории и начальная очистка.
Конструкторы канонических services только получают зависимости и не создают
директории, executor, движки, фоновые потоки или native окна.

Service JobStore получает ports и объекты явно. Совместимый JobStore(root) находится
в bootstrap как подкласс только с конструктором сборки. Аналогично сохранены
старые конструкторы JobExecution, InputTracker и PresetStore(storage).
Основное поведение не дублируется в этих подклассах. Для профилей используется JsonPresetRepository:
в infrastructure больше нет save/delete сценария профиля, только list/write IO.
PresetService держит reentrant transaction lock от чтения до проверки и записи;
ID генерируется только после успешной проверки. Legacy path/lock/_write доступны
через constructor facade для существующих Python-потребителей.

ApplicationServices публикуется через store.features и app.state.features.
HTTP и native editor/archive/preview adapters вызывают общие services. Файловые
grants, чтение HTTP UploadFile, MIME/sheet inspection и нативная системная интеграция
пока остаются адаптерами — их физическое размещение меняется на этапе 5.
Profile routes используют app.state.presets, сохраняя прежнюю точку подмены.

## Сохраняемые контракты

- Job, Options, Preset, ScanSettings и постоянные file IDs остаются domain-моделями.
  JSON-схемы, defaults, каталог и вся OpenAPI-схема (17 путей) совпали с этапом 3.
- Повтор выбирает связанные ID/параметры в исходном порядке, копирует только
  выбранные входы; неудачное копирование удаляет только новую workspace.
- Filesystem size/copy/move/cleanup и часы вызываются через ports. Path используется
  в services для построения имён, без stat/open/read/write/resolve.
- BatchResult/WorkerError теперь определены в domain.conversion_results. Engine
  adapter переэкспортирует те же типы; JSON worker-протокол и frozen CLI flags сохранены.
- Отмена до публикации или во время completion callback не оставляет ready outputs.
  Внешние результаты не удаляются; оригиналы и входы для допустимого повтора защищены.
- Сохранение профилей/истории и порядок locks/callbacks не менялись. Одна очередь
  владеет своим scheduler, executor, временными grants и completion handler.
- Application PreparationError содержит reason (invalid/resource_limit/engine_missing).
  В service API нет status_code. Старые app.job_preparation/app.local_files adapters
  преобразуют причины в прежний app.errors.PreparationError 400/429/503, сохраняя
  сообщение, code и parameters. Внутренний service/facade код выдаёт application error,
  а не транспортный status; для прямых canonical вызовов перехватывается service error.
- Scan data URL и ограничения выделены в domain.scan_inputs; legacy low-level helper
  и EditorService используют одно правило. Decoder/worker остаётся в infrastructure.
- DesktopApi.process_scan работает и при отсутствии InputService, как прежде.

Registry config/backend-module-aliases.json содержит 51 alias. Старые app.jobs,
app.job_execution и app.presets указывают на composition-root constructors.
Остальные mutable engine/cache/config aliases сохраняют один объект. Поэтому
старые monkeypatch-точки реальных движков и кэшей продолжают работать; legacy
preparation capability callback также считывается динамически.

## Упаковка и проверки

Setuptools явно включает bootstrap как py-module. Оба spec включают его в hiddenimports
и очищают bootstrap code cache; discovery domain/infrastructure/services проверен.
Финальный wheel построен из свежего дерева после последнего изменения upload-preview:
184 Python-файла, включая bootstrap.py, совпали с исходниками байт-в-байт.
Единственный VERSION остаётся infrastructure/VERSION, значение 1.2.24 не менялось.
В пяти locks изменён только digest манифеста; project dependencies/extras и тела
locks совпадают с сохранённым состоянием этапа 3. Editable mapping обновлён без deps.

Точный итог прогонов и ограничения находятся в разделе этапа 4 плана и machine report.
Полный all-run прошёл: 509 Python, 1 Cocoa-пропуск, 74 Node и 16 browser suites.
После последней адаптации upload-preview отдельно прошли 14 затронутых API/RAW/comparison
кейсов. Это пересекающиеся тесты, они не прибавляются к числу уникальных кейсов.
Первичные проверки дали 67 passed, boundary/ports — 92 passed, финальные отдельные
service cases — 16 passed. Fake ports проверяют создание, retry/rollback, частичный
успех, cancellation publication race и атомарность профилей без реального диска/движков.
Отдельный Python импортирует все services с запретом bootstrap/infrastructure/app/UI.

Первый targeted запуск остановился на конфликте имени list в аннотации порта;
future annotations исправили загрузку, последующие проверки прошли. Начальный backup
ошибочно исключил код infrastructure/storage: оригинальный архив сохранён, пять файлов
дополнены из wheel этапа 3 после точной сверки со всеми stage3 source hashes.
Для contract comparison используется before-complete.zip; snapshot-recovery.json
фиксирует восстановление. Пользовательские данные не восстанавливались и не менялись.

Новые EXE/MSI/PKG, native macOS CI, подпись и installer lifecycle не выполнялись:
это этап 9. Старые установщики не заменялись. Services не следует считать проверенными
в новой frozen-сборке только по успешным wheel/discovery/source-тестам.

Машинный отчёт: [services-stage4-verification.json](architecture/services-stage4-verification.json).

На этапе 5 transport-реализации перенесены в [api/desktop](API-DESKTOP.md);
добавлены InspectionService/FileInspector и LocalInputsService.validate_originals.
Числа выше относятся к историческому прогону этапа 4.
