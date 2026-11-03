# Проверка целевой структуры Forma 1.2.24

Этап 9 плана структурной миграции завершён 3 ноября 2026: **9 из 9 — 100%**.
Source/macOS проверки выполнены 2 ноября, MSI и упаковка Windows — 3 ноября.
Машинный отчёт: [final-stage9-verification.json](architecture/final-stage9-verification.json).

## Source и Windows MSI

564 Python passed, 1 Cocoa skipped на Windows; 77 Node passed; все 16 browser
suites прошли на Edge. Ruff/dependency metadata passed. Все 564 прежних Python
case IDs сохранены, добавлен один spec regression guard. Source evidence:
storage/test-results/runs/20261102-152619-10712, 20261102-153223-25116 и
20261102-153515-4172. Первый all-run не получил NODE_PATH и остановился до
Playwright; browser suites затем отдельно прошли с правильным окружением.

StageOnly release MSI и отдельный TestMode MSI собраны. Шесть lifecycle стадий
прошли: base, add-components, repair, upgrade, ожидаемый reject-downgrade и remove.
Проверены реальные конвертации core/full установки, SHA256 всех выбранных файлов,
восстановление повреждённого frontend файла, сохранение user sentinel и отсутствие
изменений установленной пользовательской Forma. Тестовая копия удалена.

Release/TestMode MSI содержат одинаковые File/MsiFileHash/Media payload tables:
3615 file rows, 3252 hash rows, 6 embedded cabinets. WebView2 hash проверен через
извлечение CAB; shell/OpenWith registration — read-only. Portable ZIP пересоздан,
все 3614 файла проверены по CRC, EXE/frontend — побайтово.

Windows кандидат: release/installers/structure-20261103/Forma-Setup-1.2.24-x64.msi
(800461256 bytes), SHA256 b8ffa64233ebfcd8f7aba1d30a6eaafe09a3603f97ec7ae584e109ed9431d694.
Portable: release/Forma-Windows-x64.zip (588260964 bytes); SHA256 в машинном отчёте.

## Исходники и совместимость

Целевые каталоги описаны в [CODE-MAP.md](CODE-MAP.md), границы слоёв — в
[STRUCTURE-MIGRATION-PLAN.md](STRUCTURE-MIGRATION-PLAN.md). Legacy app,
forma_desktop и прежние tools entrypoints сохраняются как совместимые delegates.
Поддержка прежних профилей/истории проверяется существующими regression tests.

Перед этапом сохранены 738 файлов (storage/architecture-stage9/before.zip,
before-sha256.json). На этапе 9 runtime backend/frontend и зависимости не менялись.
Исправлены оба PyInstaller spec: включены legacy packages; macOS spec перестал
добавлять tools в sys.path и затенять сторонний packaging. Добавлен unit guard.
Browser scan test теперь ждёт завершения async restore перед сравнением точных
пикселей; его assertions по сохранности черновика и Undo/Redo сохранены.

## Windows frozen

Сборка canonical tools/build/build-desktop.ps1 и последующая корректирующая
PyInstaller сборка завершились. EXE SHA256:
db1ffffa5c9361043cabe446a50b5c79c2e8ad20b1b76387c3b8ff6b87aec4e7.
В bundle проверены bytecode 212 собственных Python-модулей и все 69 frontend files.

Все восемь isolated frozen checks прошли: reliability, compression, input rotation,
PDF editor, photo settings, local files, comparison и presets. Presets включают
настоящий RU/EN OCR и повторное открытие профиля после перезапуска.
Четыре live API проверки прошли: desktop, tasks, extended и desktop saving.
Проверены отмена OCR/повтор, реальный NEF, архивы/книги и автосохранение.
Настоящий WebView2 загрузил canonical frontend и pywebview bridge; язык RU/EN/RU
и настройки изолированного каталога проверены через реальный bridge.

Evidence: storage/architecture-stage9/frozen-results.json, live-frozen-results.json,
bundle-verification.json, native-ui.json, native-window.png и соответствующие logs.
Все новые test profiles/results изолированы в storage. Тяжёлый RAW fixture получен
из rawpy upstream; origin и hashes сохранены в raw-fixture.json.

## macOS

Native CI [41444682590](https://github.com/VadimSokolovGit/forma-converter/actions/runs/41444682590)
полностью прошёл на commit 4a98af9390a43c1dec14386a42da5f92850fa587: оба
архитектурных bundle/component, universal PKG, установка и проверки приложения
на Apple Silicon и Intel. Platform Python suite: 27 passed на каждой архитектуре.
PKG находится в [приватном draft](https://github.com/VadimSokolovGit/forma-converter/releases/tag/untagged-fd1cd9ba891528ab8443)
structure-ci-41444682590; опубликованный релиз не заменялся. Размер universal PKG:
1416887370 bytes. SHA256:
1c12b8f6e4871ae145fd3f42811a852814a209c9f6326c84ea418979cbcfe837.
GitHub metadata: storage/architecture-stage9/macos-release-final.json.

После исправления browser-only race новый commit
4a98af9390a43c1dec14386a42da5f92850fa587 отправлен в разрешённую пользователем
ветку refactor/forma-1.2.24. Его source CI 41444682508 и native CI 41444682590
успешно завершились. Windows build/lifecycle jobs source CI были skipped по
условиям workflow; они не подменяют локальный TestMode результат.
Snapshot commits создавались отдельным GIT_INDEX_FILE и
commit-tree: локальные branch/HEAD и пользовательский index не переключались.

## Неуспешные попытки и границы проверки

Первый frozen check выявил app.input_progress, пропущенный в spec; после включения
legacy packages выполнена новая сборка и полный frozen набор. Первый macOS CI
выявил затенение packaging; исправление проверено unit test и настоящей сборкой.
Первый Windows source CI выявил race в Undo test; исправление прошло targeted
browser test с OCR. Эти первоначальные попытки не считаются успешными.
Неуспешные fixture/harness probes (пустой PDF вместо скана, import path, запуск
до готовности WebView и ожидание скрытой кнопки) сохранены в storage и не
подменяют успешные результаты окончательных запусков.

На Windows Cocoa case пропускается; native Cocoa проверяется на macOS CI.
Сохраняется прежнее Starlette/httpx deprecation warning. macOS использует ad-hoc
подпись, без Developer ID и Apple notarization. Windows Authenticode не выполнялся.
Нет проверки в отдельной чистой Windows VM; installer lifecycle проводится
изолированным TestMode MSI на текущем Windows host. Настоящая пользовательская
установка и прежние опубликованные установщики не заменяются.

Upgrade использует отдельный fixture следующей версии; отдельная миграция со
старого релиза в этом прогоне не проверялась. msilib diagnostics выдают прежнее
предупреждение об удалении модуля в Python 3.13; Windows packaging выполнен на 3.12.
Первую тихую WiX попытку прервали для диагностики; verbose повтор показал работу
smartcab и завершился exit 0. Прерванная попытка не засчитывается как pass.
