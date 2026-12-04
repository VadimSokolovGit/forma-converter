# Инструменты Forma

Команды выполняются из корня проекта. Реализации разделены по назначению;
прежние tools/*.py/ps1/sh/cjs и tools/benchmarks команды сохранены как короткие
совместимые delegates. Setup/start/test/check остаются стабильными точками входа.

```text
tools/
  build/
    build-desktop.ps1, build-macos.sh
    project_metadata.py, sync_dependencies.py
    prepare_calibre.py, prepare_macos.py, fetch_ocr_models.py
    prepare-webview2.ps1, make_desktop_icon.py, vendor_swagger.py
  packaging/
    build-installer.ps1, build-msi.ps1, finalize-installer.ps1
    package_desktop.py, package_macos.py
    installer_layout.py, msi_layout.py, shell_integrations.py
    prepare_msi_toolchain.py
  diagnostics/
    msi_info.py, verify_msi_payload.py, verify_shell_package.py
    capture-css-baseline.cjs, compare-css-captures.py
    benchmark-installer-start.ps1, benchmark-installer-extract.ps1
    benchmarks/                  conversion/batch measurements and instructions
  test.py, check.ps1              stable test runners
  setup.*, start.*               stable user commands
  ...                            compatibility delegates only
```

| Задача | Каноническая команда/модуль |
| --- | --- |
| Версия и dependency metadata | build/project_metadata.py, build/sync_dependencies.py |
| Подготовка движков и ресурсов | build/prepare_*.py, fetch_ocr_models.py, prepare-webview2.ps1 |
| Desktop source build | build/build-desktop.ps1 или build/build-macos.sh |
| MSI | packaging/build-installer.ps1 → build-msi.ps1 → finalize-installer.ps1 |
| Portable/macOS package | packaging/package_desktop.py, package_macos.py |
| Layout и shell integration | packaging/installer_layout.py, msi_layout.py, shell_integrations.py |
| Read-only MSI inspection | diagnostics/msi_info.py, verify_msi_payload.py, verify_shell_package.py |
| CSS/benchmark diagnostics | diagnostics/capture-css-baseline.cjs, compare-css-captures.py, benchmarks/ |
| Source/browser tests | test.py/check.ps1; реализации — tests/unit, integration, browser |
| Frozen/installer checks | tests/integration/frozen и tests/installer; здесь остаются совместимые commands |

Безопасные команды проверки metadata и исходников:

```powershell
.venv/Scripts/python.exe tools/build/project_metadata.py
.venv/Scripts/python.exe tools/build/sync_dependencies.py --check
.venv/Scripts/python.exe tools/test.py quick
```

Helper modules импортируются по tools.build.*, tools.packaging.* и tools.diagnostics.*.
Legacy imports дают тот же canonical object; registry — config/tool-module-aliases.json.
Скрипты с непосредственным созданием архивов/иконок, загрузками и benchmarks остаются
явными CLI; их перенос проверяется syntax/inert probes, без запуска этих операций.
Generated dependency headers намеренно сохраняют стабильные старые команды.

Source/browser all не собирает и не устанавливает MSI/PKG. Native build/sign/install
проверяется отдельно на этапе 9; frozen smoke требует готовую сборку, installer
lifecycle — disposable систему. Данные/cache/reports находятся в storage, сборки —
в release. tools/build является исходным кодом и не должен исключаться из snapshots
как generated build directory; генерируемые файлы находятся в storage/build.

[Структура tools](../docs/TOOLS-STRUCTURE.md) · [Тесты](../docs/TESTING.md) ·
[Installer lifecycle](../docs/INSTALLER-TESTING.md) · [Разработка](../docs/DEVELOPMENT.md).
