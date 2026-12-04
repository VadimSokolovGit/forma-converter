# Проверки Forma

Запускайте команды из корня проекта после установки Python 3.12 и зависимостей
из `requirements/requirements-desktop-lock.txt` с `--require-hashes`.
Для проверок движков нужны OCR-модели и Calibre: `tools/build/fetch_ocr_models.py` и
`tools/build/prepare_calibre.py`. Отсутствие платформы или движка не означает успешную проверку.

Единый запуск — `.venv/Scripts/python.exe tools/test.py GROUP`.
PowerShell-обёртка: `./tools/check.ps1 -Group GROUP`. Без аргумента она запускает `all`.

| Группа | Содержимое |
| --- | --- |
| quick | Проверка dependency metadata, общий Ruff, unit и все JavaScript-тесты |
| lint | Dependency metadata и Ruff исходников, tools и tests |
| unit | Только tests/unit: модели, metadata и guards без API/native/движков |
| integration | tests/integration и source layout-контракты tests/installer; CLI исключены |
| python | Полный pytest: unit и integration одним запуском |
| javascript | Все `tests/unit/*.test.mjs`, без ручного устаревающего списка |
| browser | 13 основных последовательных браузерных сценариев |
| browser-extended | Дополнительные прежние settings/photo/file-grid сценарии |
| all | lint, полный Python, JavaScript, browser и browser-extended |

Python-группы определяются физическими каталогами. tests/conftest.py содержит
только общую конфигурацию и маркеры; он не импортирует приложение. Web/image fixtures
находятся в tests/integration/conftest.py. Helpers и генераторы — tests/fixtures:
обычные модули импортируются вместо прежних tests.conftest/test_*.py.

Каталог config/test-suites.json содержит project-relative пути unit-файлов и всех
16 browser suites. Runner передаёт pytest явный tests/unit либо tests/integration
и tests/installer; полный Python — явный tests. Это предотвращает сбор tools и
временных рабочих копий при внешнем -c. Pytest norecursedirs также исключает
служебные каталоги. `-m unit` фильтрует после collection, поэтому для изоляции
используйте tools/test.py unit или явный tests/unit.

Integration/frozen и installer/macos исключены через collect_ignore. Это отдельные
CLI-программы для готовых сборок/одноразовых систем; обычный all не запускает их.
Tests/installer/test_installer_layout.py проверяет source-данные и не устанавливает MSI.

Примеры точечного запуска:

```powershell
.venv/Scripts/python.exe -m pytest -c src/backend/pyproject.toml tests/unit -q
.venv/Scripts/python.exe -m pytest -c src/backend/pyproject.toml tests/integration/test_api.py -q
node --test tests/unit/*.test.mjs
```

Подробности переноса, совместимые команды и границы: [TEST-STRUCTURE.md](TEST-STRUCTURE.md).

Для браузерных сценариев:

```powershell
npm ci --prefix config/ui-tests --ignore-scripts
./config/ui-tests/node_modules/.bin/playwright.cmd install chromium
$env:NODE_PATH = Join-Path $PWD 'config/ui-tests/node_modules'
.venv/Scripts/python.exe tools/test.py browser
# Для уже установленного Edge:
.venv/Scripts/python.exe tools/test.py browser --browser msedge
```

`tests/browser/support/ui-test-runtime.cjs` выбирает текущий Python через FORMA_TEST_PYTHON,
запускает один `ui_test_server.py` на сценарий, ограничивает ожидание готовности
30 секундами и завершает сервер через stdin с резервным принудительным завершением.
Сам сервер создаёт временные fixtures/историю, выбирает свободный порт и закрывает
LocalServer в finally. Каждый сценарий получает свежий профиль. Общая функция
launchBrowser выбирает Chromium по умолчанию или FORMA_TEST_BROWSER и сохраняет
снимки ещё открытых страниц перед закрытием браузера, включая падения утверждений.
Верхний runner ограничивает время сценария, при таймауте завершает принадлежащее ему
дерево процессов и прекращает набор. Следующий сценарий не перекрывает предыдущий.

Основной browser-набор проверяет темы/RU–EN, lifecycle, сохранение состояния при
переключении языка, профили, выборочную распаковку, сжатие и предел размера,
PDF/image/scan редакторы, пользовательский текст, shell intake и общие адаптивные
сценарии. `test-ui.cjs` дополнительно вызывает format-preview и wide-layout модули.
Stub нативного bridge/media в отдельных сценариях не проверяет реальный Explorer,
системный clipboard или macOS WebView; эти проверки относятся к нативной сборке.

Каждый запуск создаёт `storage/test-results/runs/<дата-время-pid>/`: отдельные
output.log, result.json, pytest junit.xml и browser page-*.png. Старые специализированные
снимки в storage/test-results и подробный storage/ui-tests/result.json также сохранены.
Ошибки выводятся в терминал, ненулевой код останавливает проверку. Отсутствующий Node
или Playwright является ошибкой, а не молчаливым пропуском.

Windows CI на push/PR запускает quick, integration, browser и browser-extended с установленным Chromium;
артефакты журналов и снимков выгружаются даже после отказа. Сборка/тесты установщика
работают отдельными jobs только по тегу или явному build_release, после обычных проверок.
macOS CI использует нативную архитектуру и свой lock; его Finder/Cocoa тест нельзя
считать выполненным на Windows.

Долгие installer-проверки выполняются только после сборки на этапе релиза:
`tests/installer/test-installer.ps1` — чистая disposable Windows/VM с явно заданным Installer,
`tests/installer/test-installer-sandbox.ps1` — доступный Windows Sandbox,
`tools/test-msi*.ps1` — профильные layout/dialog/install/upgrade проверки.
Читайте `INSTALLER-TESTING.md` перед реальной установкой. Обычные группы тестового
runner не запускают эти операции и не меняют установленное пользовательское приложение.

Этап 5: tests/integration/test_api_desktop_boundaries.py проверяет factory/DI, CLI, desktop
startup с настоящим loopback и подменённым окном, worker flags и secondary instance.
Message-code guard сканирует также api и desktop. Нативное окно/frozen installer
проверяется отдельно; подробности: [API-DESKTOP.md](API-DESKTOP.md).

Этап 6: frontend-structure.test.mjs проверяет imports/HTML/раннюю тему/каскад CSS,
а test_frontend_structure.py — canonical assets, legacy redirects, query/HEAD и
границу static root. Полный Node discovery включает новый файл автоматически;
все 16 browser suites используют канонические пути frontend.
