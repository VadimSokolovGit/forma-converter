# Infrastructure: движки, процессы и хранение

Этап 3 [плана структуры](STRUCTURE-MIGRATION-PLAN.md) выделяет конкретные адаптеры
в `src/backend/infrastructure/`. Слой не импортирует app, HTTP/native адаптеры
или реализации services. Допустимы domain, собственные реализации и определения
интерфейсов из services.ports. На этапе 4 прикладные сценарии выделены в [services](SERVICES.md); ниже также
сохранены пояснения к первоначальному переносу этапа 3.

```text
infrastructure/
  config.py, paths.py        runtime-пути и конфигурация среды
  version.py, VERSION       единственный источник версии и его reader
  installation.py           сведения о компонентах и платформенные подсказки
  engines/
    capabilities.py         обнаружение установленных движков
    converters/             адаптеры форматов и вспомогательная обработка
    archive_contents.py     чтение и выборочное извлечение элементов архивов
    ocr_resources.py         поиск моделей OCR
    media_progress.py
    pdf_progress.py
    pdf_text.py
  processes/
    runner.py               CLI, timeout, отмена, остановка своего process tree
    execution.py            контекст отмены, thread-local и файловый progress IPC
    conversion.py           запуск и наблюдение за изолированными конвертациями
    job_scheduler.py        executor, futures, events, постановка/отмена очереди
    resources.py            память, слоты и тяжёлые операции
    timeouts.py
    process_tree.py
  storage/
    job_history.py          manifests, atomic save, lock, IO retention/recovery
    job_downloads.py        download pins, ZIP, per-job archive locks
    presets.py              JSON-хранилище профилей
    temporary_files.py      grants/readers, leases и безопасная очистка
  files/
    local_files.py          fingerprints, проверка оригиналов, ограничения ресурсов
    inspection.py           определение типа содержимого
  editors/
    images.py
    scans.py
    scan_processing.py
  workers/
    conversion.py
    office.py
    ocr.py
    pdf_word.py
    scan.py
  previews.py               рендер и ограниченный общий cache предпросмотров
```

На этапе 3 перенесены 49 реализаций (57 Python-файлов с __init__).
На этапе 4 добавлен runtime.py (FS/clock/IDs), теперь инфраструктура содержит 58 файлов.
Domain содержит 21 Python-файл, включая operation_rules, conversion_results и scan_inputs. Это количество файлов, а не процент выполнения архитектуры.

## Границы и совместимое состояние

В [config/backend-module-aliases.json](../config/backend-module-aliases.json)
перечислен 71 старый module path и его каноническая реализация после этапа 5
(на этапе 3 их было 49, на этапе 4 — 51). Старый модуль
возвращает тот же объект через sys.modules. Поэтому cache, budget, thread-local,
semaphore, mutable config и monkeypatch не расходятся между двумя экземплярами.
При этом старый пакет app.converters сохраняет собственные shim-файлы: подмена
его __path__ целиком могла бы загрузить один исходник под двумя именами.

Сценарий check_admission теперь в services/local_inputs.py. App.local_files —
совместимый request adapter; fingerprint, validate_originals и file_limit остаются
только в infrastructure.files.local_files. Infra не импортирует application-сценарии.

Старые worker module entrypoints `python -m app.*_worker` сохраняются через runpy.
Обычные импорты старого worker дают канонический модуль. Новые source-команды
используют infrastructure.workers; frozen desktop flags --office-worker,
--ocr-worker, --pdf-word-worker, --scan-worker, --conversion-worker сохранены.
Настоящий executable на этом этапе не пересобирается; новый frozen запуск
этих flags ещё необходимо проверить на этапе 9.

Правила восстановления прерванного задания, срока хранения, возможности выдачи
и удаления выделены в domain.history_policy. Там нет часов и файлового IO:
now/ttl передаются явно. Само удаление work/output и чтение manifests остаётся
в repository adapter. Классификация ошибок — domain.failure, а ограничения имени
и количества новых профилей — domain.presets.validate_new_preset. Их тексты,
metadata, сроки и порядок блокировок сохранены.

## Порты

При переносе этапа 3 были введены следующие контракты; на этапе 4 добавлены
FS/clock/engine/editor/profile ports и прикладные сценарии (см. SERVICES.md):

| Контракт | Где используется |
| --- | --- |
| JobRepository | Scheduler и download adapter получают repository явно |
| TaskExecutor / SubmittedTask | Scheduler может работать с переданным executor и отменять future |
| CancellationToken | Контекст исполнения принимает совместимый сигнал с is_set() |
| CapabilityProvider | Legacy validate_formats допускает явно переданную функцию обнаружения движков |

Контракты не импортируют infrastructure. Repository.lock должен быть reentrant:
операция адаптера может вызвать repository.update под той же блокировкой.
Executor принадлежит жизненному циклу очереди, включая shutdown(wait=True).
Порты описывают текущие реальные потребности адаптеров; это ещё не завершённый
набор интерфейсов будущих сервисов. JobStore/JobExecution, подготовка, InputTracker и профили теперь в services;
конструирование — в bootstrap. HTTP/native transport adapters остаются до этапа 5.

## Пути, версия и упаковка

Канонический VERSION перемещён в infrastructure/VERSION, значение не изменилось:
1.2.24. В source больше нет app/VERSION. app.version возвращает канонический reader.
Обновлены setuptools dynamic version/package-data, tools metadata readers,
PowerShell defaults, workflow version assertion и оба PyInstaller spec.
В пяти locks обновлён только manifest digest; тела зависимостей сохранены.

Config остаётся на той же глубине пакета, поэтому его расчёт source root не меняется.
OCR resources находятся на уровень глубже: source root исправлен на parents[2].
Тесты проверяют source и frozen ветки поиска моделей, env override остаётся прежним.
Ресурсы backend и frontend физически не перемещались.

Wheel собирался из отдельной копии актуальных исходников без прежнего build-cache.
Все 167 Python-файлов пакетов app/domain/infrastructure/services/forma_desktop
совпали с source байт-в-байт, VERSION присутствует только по новому пути.
Editable-установка обновлена без установки/обновления зависимостей.

Оба spec явно обнаруживают infrastructure/domain/services и включают старые пути
из registry aliases; проверены фактические discovery-списки и синтаксис spec.
Frozen integrity-проверка теперь учитывает новые модули и новый путь VERSION.
Саму новую сборку EXE/MSI/PKG, подпись и installer lifecycle здесь не запускали.
Прежние опубликованные установщики сохраняются до итогового этапа 9.

## Проверки

До переноса сохранён точный рабочий снимок этапа 2, включая незакоммиченные изменения:
storage/architecture-stage3/before.zip и before-sha256.json. Сравнение после переноса
подтвердило равенство всей OpenAPI-схемы (17 путей), схем Job/Options/Preset/ScanSettings,
defaults и матрицы выбора движков. Снимок только для аудита; git reset не выполнялся.

Первичные проверки: 77 прошли; новые boundary/ports/alias/worker/process проверки:
59 прошли. Включена настоящая остановка своего дочернего процесса по сигналу отмены
с проверкой отсутствия PID после завершения. Старый и новый conversion-worker CLI
реально преобразуют CSV→JSON и освобождают lease. Изолированный Python импортирует
всю infrastructure с запретом legacy app, HTTP/native и services implementations.

Полный sequential all-run завершился успешно: 491 Python-тест прошёл, 1 Cocoa-тест
пропущен; 74 Node и все 16 browser suites прошли. Сохранены все 433 сценария этапа 2:
для трёх param IDs явно учтено изменение имени канонического module object.
После уточнения безопасного cleanup process case отдельно повторён и прошёл.
[Машинный отчёт](architecture/infrastructure-stage3-verification.json) содержит
точные результаты, source hashes, соответствия ID и ограничения native-сборок.
