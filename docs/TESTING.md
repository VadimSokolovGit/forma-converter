# Проверки Forma

Запускайте команды из корня проекта после установки Python 3.12 и зависимостей
из `requirements/requirements-desktop-lock.txt` с `--require-hashes`.
Для проверок движков нужны OCR-модели и Calibre: `tools/fetch_ocr_models.py` и
`tools/prepare_calibre.py`. Отсутствие платформы или движка не означает успешную проверку.

Единый запуск — `.venv/Scripts/python.exe tools/test.py GROUP`.
PowerShell-обёртка: `./tools/check.ps1 -Group GROUP`. Без аргумента она запускает `all`.

| Группа | Содержимое |
| --- | --- |
| quick | Проверка dependency metadata, общий Ruff, unit и все JavaScript-тесты |
| lint | Dependency metadata и Ruff исходников, tools и tests |
| unit | Изолированные контракты, модели, подготовка запросов и metadata |
| integration | Все остальные Python-тесты: API, файловая система, движки, платформы |
| python | Полный pytest: unit и integration одним запуском |
| javascript | Все `tests/*.test.mjs`, без ручного устаревающего списка |
| browser | 13 основных последовательных браузерных сценариев |
| browser-extended | Дополнительные прежние settings/photo/file-grid сценарии |
| all | lint, полный Python, JavaScript, browser и browser-extended |

Состав unit и browser хранится в `config/test-suites.json`. `tests/conftest.py`
назначает pytest-маркеры unit/integration при сборе; новые Python-тесты автоматически
попадают в integration, пока явно не выделены в unit. Имена/пути существующих тестов
сохранены. Можно использовать обычный pytest `-m unit`, `-m integration` или отдельный файл.
Проверки структуры installer в pytest работают с данными и не устанавливают MSI.

Для браузерных сценариев:

```powershell
npm ci --prefix config/ui-tests --ignore-scripts
./config/ui-tests/node_modules/.bin/playwright.cmd install chromium
$env:NODE_PATH = Join-Path $PWD 'config/ui-tests/node_modules'
.venv/Scripts/python.exe tools/test.py browser
# Для уже установленного Edge:
.venv/Scripts/python.exe tools/test.py browser --browser msedge
```

`tools/ui-test-runtime.cjs` выбирает текущий Python через FORMA_TEST_PYTHON,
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
`tools/test-installer.ps1` — чистая disposable Windows/VM с явно заданным Installer,
`tools/test-installer-sandbox.ps1` — доступный Windows Sandbox,
`tools/test-msi*.ps1` — профильные layout/dialog/install/upgrade проверки.
Читайте `INSTALLER-TESTING.md` перед реальной установкой. Обычные группы тестового
runner не запускают эти операции и не меняют установленное пользовательское приложение.
