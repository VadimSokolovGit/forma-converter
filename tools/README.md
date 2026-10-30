# Каталог инструментов Forma

Команды сохраняют прежние пути: на них ссылаются CI, spec, документация и внешние
пользовательские сценарии. Организация по назначению приведена ниже; общий вход
в проверки — test.py. Перемещение скриптов без проверки ссылок не требуется.
Все команды запускаются из корня проекта, а не из этой папки.

| Область | Инструменты |
| --- | --- |
| Установка и запуск | setup.cmd/setup.ps1, start.cmd, start-desktop.ps1 |
| Зависимости и версия | sync_dependencies.py, project_metadata.py |
| Подготовка ресурсов | prepare_calibre.py, prepare_macos.py, fetch_ocr_models.py, prepare-webview2.ps1, prepare_msi_toolchain.py, make_desktop_icon.py |
| Desktop build | build-desktop.ps1, build-macos.sh; spec находятся в deploy/ |
| Упаковка | package_desktop.py, package_macos.py, build-installer.ps1 → build-msi.ps1 → finalize-installer.ps1 |
| Installer layout | installer_layout.py, msi_layout.py, msi_info.py, shell_integrations.py, verify_shell_package.py |
| Исходные тесты | test.py, check.ps1; каталог config/test-suites.json |
| Browser | ui-test-runtime.cjs, ui_test_server.py, test-ui.cjs, test-*-ui.cjs; модули test-format-preview.cjs и test-wide-layout.cjs вызываются основным сценарием |
| Frozen smoke | smoke_reliability.py, smoke_compression.py, smoke_pdf_editor.py, smoke_photo_settings.py и остальные smoke_*.py |
| Установка/обновление | test-installer.ps1, test-installer-sandbox.ps1, test-msi.ps1, test-msi-upgrade.ps1, test-msi-dialogs.ps1, test-isolated-installer.ps1 |
| Диагностика UI | capture-css-baseline.cjs, compare-css-captures.py, benchmark-installer-*.ps1 |

Обычные quick/python/browser группы не собирают и не устанавливают MSI/PKG.
Frozen smoke требует готовую release-сборку. Installer lifecycle требует явно доступную
одноразовую Windows/VM; прочитайте [INSTALLER-TESTING.md](../docs/INSTALLER-TESTING.md).
Локальные отчёты и cache находятся в storage, сборки — в release. Скрипты legacy
проверок сохранены ради воспроизводимости; новый основной Windows installer — MSI.

[Запуск проверок](../docs/TESTING.md) · [Разработка](../docs/DEVELOPMENT.md) ·
[Карта проекта](../docs/CODE-MAP.md) · [Зависимости](../docs/DEPENDENCIES.md)
