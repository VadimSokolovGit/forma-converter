# Организация tools после этапа 8

Последующий этап 9 также завершён: реальные сборки и installer lifecycle описаны
в [итоговом отчёте](VERIFICATION-STRUCTURE-1.2.24.md). Ниже сохранён объём этапа 8.

Канонические инструменты находятся в tools/build, tools/packaging и
tools/diagnostics. Перенесены 29 файлов, включая benchmark scripts/README.
[Каталог команд](../tools/README.md) описывает назначение каждого раздела.

## Пути и совместимость

Старые команды tools/*.py/ps1/sh/cjs и tools/benchmarks/*.py сохраняются.
Python delegates выполняют canonical file через runpy при CLI-запуске, а при
обычном import возвращают canonical module. Именованные helper imports
перечислены в config/tool-module-aliases.json (16 aliases). Registry не означает,
что импорт всех CLI безопасен: часть прежних команд выполняет подготовку ресурсов
или архивирование на уровне сценария. Проверки таких CLI используют инертные цели.

Все internal imports helper-модулей явные: tools.build.project_metadata,
tools.packaging.installer_layout/shell_integrations и tools.diagnostics.msi_info.
Прямые packaging CLI добавляют project root перед absolute tools imports, поэтому
их --help работает и из другой папки. ROOT/VERSION/resources вычисляются с новой
глубины __file__, без привязки к пользовательскому Desktop.

PowerShell команды используют корень ../.. относительно нового каталога;
packaging/build-msi.ps1 обращается к build/prepare-webview2.ps1. Сохранены param
contracts, строки с пробелами, switch flags и исходные BOM/CRLF. Canonical Bash
build script использует LF, cd на два уровня и сохраняет macOS platform guard.
Старый Bash entrypoint делает exec canonical script с исходными аргументами.

Setup/start/test/check остаются на прежних путях. Их внутренние вызовы, tests и
workflows используют новые пути. Generated pip input/lock headers сохраняют
старые поддерживаемые команды: зависимости, hashes и generated metadata из-за
переноса не меняются. Скрипты тестов, перенесённые на этапе 7, остаются в tests;
дополнительные copies/build pipelines не создавались.

## Проверки без сборки

Metadata version и sync --check проверяются по старым и новым путям. Packaging
--help проверяется из временной другой папки. Unit tests подтверждают identity
старых/canonical helper modules и ROOT. Source layout и platform shell contracts
проверяются прежними integration/installer tests.

20 Python/CJS delegates и Bash delegate проверяются на инертных целях: Unicode,
аргументы с пробелами и ненулевой exit status. 7 PowerShell delegates проверяются
на инертных целях с сохранёнными param contracts. Это не запускает подготовку
движков, сборку, установку, benchmark или публикацию. Реальные Bash команды на
Windows подтверждают только отказ platform guard до build-операций.

Syntax проверяется для Python/CJS/PowerShell/Bash, workflows — YAML parser из
установленного Playwright. References и sibling paths сверяются с реальными файлами.
Полный all-run включает все Python/Node сценарии и 16 browser suites; точные итоги
фиксируются после завершения в [плане](STRUCTURE-MIGRATION-PLAN.md) и
[машинном отчёте](architecture/tools-stage8-verification.json).

До переноса сохранены 694 файла в storage/architecture-stage8/before.zip и
before-sha256.json. Карта переносов — moves.json; первоначальные baseline/CSV
сохранены. Backend/frontend bytes, pyproject и все dependency inputs/locks
побайтово совпадают со снимком этапа 7. Все предыдущие пользовательские изменения
сохраняются; git reset, commit/push и release actions не выполняются.

## Последний этап

EXE/MSI/PKG, подпись, реальные macOS/native WebView и installer lifecycle не
запускались. Эти проверки относятся к этапу 9 и требуют соответствующей платформы
или disposable runner. Syntax/help/inert probes не объявляются native build-тестом.
При следующем snapshot tools/build надо включать как исходники; исключать следует
storage/build и другие генерируемые каталоги, а не любое имя build.

Итог этапа 8: все 20 групп полного прогона успешны — 563 Python passed,
1 Cocoa skipped, 77 Node и 16 browser suites. Все 562 прежних Python IDs и
77 Node имён сохранены. Отдельно unit runner — 38 passed; targeted наборы
пересекаются с полным прогоном. Последний native/release этап остаётся незавершённым.

Финальный Git-аудит обнаружил, что общее build/ правило скрывало tools/build.
Добавлено точечное !tools/build/ в .gitignore: все canonical source files видны Git,
а __pycache__ и storage/build остаются ignored. Исходный .gitignore сохранён отдельно
в storage/architecture-stage8/before-gitignore. Это изменение VCS config сделано
после full-run и проверено git check-ignore --no-index, без изменения исполняемого кода.

После исправления Git visibility полный Ruff повторён для src/backend/tools/tests
и прошёл, включая tools/build. Исполняемый код после full-run не менялся.
