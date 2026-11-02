# Domain: модели и чистые правила

Этап 2 [плана структуры](STRUCTURE-MIGRATION-PLAN.md) выделяет канонический пакет
`src/backend/domain/`. Его допустимые зависимости: собственные модули, Pydantic
и чистые средства стандартной библиотеки. Дополнения этапа 3 описаны в
[INFRASTRUCTURE.md](INFRASTRUCTURE.md); этапа 4 — в [SERVICES.md](SERVICES.md).
Здесь нет HTTP/native адаптеров,
обнаружения движков, хранения файлов, процессов, потоков и чтения окружения.

| Модуль domain | Ответственность |
| --- | --- |
| models | Job, OutputFile, InputFailure, InputProgress и миграция старых JSON-заданий |
| settings | Семейства UserSettings, Options и PdfPageEdit; совместимый плоский DTO |
| input_files | FileSettings/InputFile, постоянные ID, позиционный legacy adapter, ConversionInput |
| job_status | Состояния, активные/конечные статусы и допустимые переходы |
| errors | ConversionError, RuleError, Cancelled; код/параметры без HTTP-статуса |
| conversion_results | BatchResult/WorkerError, общие с engine/service |
| operation_rules | Допустимость convert/compress/pack/extract/pdfedit без engine discovery |
| scan_inputs | Чистое декодирование data URL и ограничения размера скана |
| history_policy | Восстановление состояний, retention и правила выдачи/удаления, без IO |
| failure | Классификация ошибок и действий по стабильной identity |
| execution_plan | Производный план и выбор поднабора файлов |
| compression_budget | Чистый расчёт индивидуальных бюджетов пакета |
| formats | Статические группы форматов и engine_for; без проверки установленных движков |
| presets | Только PresetInput/Preset и валидация сохраняемых значений |
| scan_settings | Только параметры обработки сканов |
| filenames | Нормализация отображаемого имени, без доступа к пути на диске |
| failure_categories | Стабильные категории ошибок и действий |
| notices | Сборка и объединение warning metadata |
| option_selection | Старое позиционное правило выбора настроек при повторе |
| input_progress | Проекция конечных состояний входов, время передаётся явно |

`Path` в ConversionInput и filenames используется как значение, а не как разрешение
на чтение/изменение файла. `uuid5` детерминированно восстанавливает прежние ID.
`domain.input_progress.finish_inputs(..., now=...)` не вызывает системные часы
и не меняет исходное задание. Запись прогресса, locks и throttling остались
в старом InputTracker до этапов infrastructure/services.

## Совместимость и оставшиеся адаптеры

Старые `app.models`, `app.settings`, `app.input_files`, `app.job_status`,
`app.execution_plan`, `app.compression_budget`, `app.failure_categories`,
`app.notices`, `app.option_selection` теперь переэкспортируют канонические объекты.
Это ссылки на те же классы/функции, без повторных определений и нового global state.
`app.presets` и `app.scan_editor` переэкспортируют соответствующие domain-модели,
а после этапа 3 являются module aliases соответствующих infrastructure adapters. `app.formats.catalog()` пока обнаруживает движки через
старый адаптер; матрица и engine_for находятся в domain. Эти оставшиеся реализации
переносятся на этапах 3–4, а не считаются уже выделенными services/infrastructure.

ConversionError и Cancelled имеют единственное определение в domain.errors.
Старые `app.errors.ConversionError` и `app.execution.Cancelled` сохраняют идентичность,
поэтому существующие обработчики исключений и гонка отмены работают с тем же типом.

Ошибки чистых правил теперь имеют тип `domain.errors.RuleError`, без status_code.
Это намеренное изменение внутреннего контракта прямого вызова
`UserSettings.validate_operation()`; прежний тест обновлён на domain-ошибку.
Он не является изменением HTTP-контракта. `app.job_preparation.prepare_job()` и
`app.filenames.safe_name()` преобразуют RuleError в прежний PreparationError:
429 для compression_total_minimum, иначе 400. Текст, code и parameters сохраняются.
Имеющиеся явные PreparationError(…, 429/503) в транспортной подготовке не менялись.
Для прямой проверки domain-правил следует перехватывать RuleError/ConversionError;
для старого request API — PreparationError. Новые domain-модули не импортируют app.

Форматы JSON профилей и истории, Options, идентификаторы файлов, поля metadata,
URL и desktop bridge остаются прежними. Сравнение с исходным commit этапа 1
подтвердило структурное равенство JSON-схем Job/Options/Preset/ScanSettings,
значений по умолчанию, групп/матрицы форматов и правил допустимых имён файлов.

## Упаковка и проверка границы

Setuptools включает domain*. На этапе 2 VERSION оставался в app/VERSION; на этапе 3 он перенесён в
infrastructure/VERSION вместе с metadata readers. Канонический файл один. В pyproject не менялись project dependencies,
extras или версия; в пяти lock-файлах обновлён только digest манифеста, тела locks
и все закреплённые версии/хеши пакетов сохранены.

Оба PyInstaller spec включают collect_submodules('domain') и очищают соответствующий
code cache. Frozen integrity-проверка tools/smoke_reliability.py теперь учитывает
domain-модули. Новые MSI/PKG/EXE на этапе 2 не собирались: опубликованная 1.2.24
остаётся результатом прежнего рефакторинга. Обновлённые spec и integrity-код ещё
нужно исполнить на новых frozen-сборках в этапе 9; это не заявляется выполненным.

tests/test_domain_boundaries.py проверяет разрешённые импорты (в том числе внутри
функций), отсутствие вызовов IO/часов/недетерминированного UUID в domain, импорт всех
модулей в отдельном изолированном Python с запретом app/HTTP/движков/desktop,
идентичность старых экспортов, отмену, clock injection и восстановление JSON.
AST-проверка — защита поддерживаемых исходников, а не доказательство чистоты
внутренней реализации стороннего Pydantic.

Этап 2 завершён: 432 Python-теста прошли (1 Cocoa-пропуск), 74 Node-теста и
16 browser suites прошли. После последних уточнений отдельно прошли 30
пересекающихся проверок. [Машинный отчёт](architecture/domain-stage2-verification.json)
и раздел этапа 2 плана содержат точные прогоны, ограничения и следующий шаг.
