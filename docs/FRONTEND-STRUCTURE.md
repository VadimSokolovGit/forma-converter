# Организация интерфейса

После этапа 6 плана структуры frontend имеет прямые features/shared и три
entrypoints в корне. Код браузера и pywebview использует одно дерево.

```text
src/frontend/
  app.js                 сборка: startApp / stopApp
  theme.js               синхронная тема до первого отображения
  docs.js                отдельная страница Swagger
  index.html, api.html   канонические пути скриптов и стилей
  features/
    conversion/          выбор файлов, формат, параметры и предупреждения
    compression/         уменьшение размера и архивные операции
    history/             задания, история, действия с результатами
    images/              изображение, источник и обработка сканов
    pdf/                 редактор страниц PDF
    archives/            просмотр и выбор содержимого архива
    profiles/            данные и управление профилями
    preferences/         переключение языка и подписи темы
    settings/            настройки, каталог форматов/движков, сохранение
  shared/
    i18n.js              форматирование, привязки и подписки языка
    i18n/                общие ru-messages.js и en-messages.js
    styles/
      app.css            единственная точка сборки CSS с прежним порядком imports
      tokens.css         токены и темы
      api.css            страница Swagger
      components/        стили компонентов
    api.js, desktop.js   HTTP и native bridge
    lifecycle.js         слушатели, таймеры и освобождение
    job-watcher.js       опрос заданий, retries, AbortSignal
    ...                  карточки, previews, progress, errors и UI
  assets/, vendor/       прежние ресурсы и сторонние библиотеки
```

## Границы и время жизни

Shared импортирует только shared. Общие RU/EN каталоги перенесены из
features/preferences в shared/i18n: i18n.js больше не зависит от feature.
Контроллеры preferences/language и theme-labels используют общие переводы.
Имена ключей, параметры, тексты, built-in/custom profiles и сохранённые настройки
языка/темы не изменялись. Удалённые js/ и styles/ не содержат дублирующих копий.

Модули features/shared экспортируют функции и данные. Их импорт не обращается к DOM,
не запускает таймеры и не открывает соединения. Инициализация выполняется явно из
app.js. startApp идемпотентен; stopApp освобождает экземпляр. На pagehide без bfcache
освобождение выполняется автоматически. Синхронный theme.js стоит в HTML перед
модульным app.js, без async/defer. Swagger использует отдельный docs.js с defer.

Контроллеры получают общий scope. Он регистрирует слушателей, таймеры и освобождение
ресурсов. Слушатели удалённых карточек учитываются через слабые ссылки, чтобы не
удерживать старые DOM-деревья до закрытия страницы. При освобождении очищаются очереди
миниатюр, разрешения локальных файлов, наблюдатель PDF, предпросмотры, диалоги,
наблюдатель языка и опрос входящих запросов Проводника.

Shared/job-watcher.js используется конвертацией, сжатием и PDF. Он объединяет
проверку активных статусов, интервалы, повтор временных ошибок, AbortSignal и защиту
от запоздалого ответа после остановки/замены наблюдателя. Остановка наблюдения
не отменяет само задание: явная кнопка отмены по-прежнему обращается к API.
Карточки, осмотр файлов, повороты миниатюр, индивидуальные настройки и preview queue
общие; различия операций остаются в контроллерах. Каталог форматов/движков находится
в features/settings/catalog.js. Bridge содержит API и состояние, настройки монтируются отдельно.

## Пути, стили и совместимость

HTML, Node/browser fixtures и smoke scripts используют /app.js, /theme.js,
/docs.js, /features/..., /shared/... и /shared/styles/.... Asset URLs старого вида
/js/... и /styles/... получают 307 redirect на канонический файл. Старые URL двух
каталогов переводов направлены в /shared/i18n. Query string сохраняется. Redirect
выполняется только после проверки файла через StaticFiles; неизвестные пути и выход
из корня получают 404. Физических копий JS/CSS нет; HTML и внутренние imports используют только
канонические URLs.
Адаптер: src/backend/api/frontend.py; middleware сохраняет cache/security headers.

Все 15 CSS-файлов перенесены побайтово: каскад, токены, media queries и оформление
не менялись. Из 43 JS-файлов в i18n.js изменились только два import paths
(и нормализованы окончания строк); остальные перенесены побайтово, включая RU/EN.
Assets/vendor также совпадают со снимком. Изменение дизайна не входит в этот этап.

Оба PyInstaller spec уже копируют всё дерево frontend. Будущие smoke/MSI проверки
используют новые пути; upgrade baseline поддерживает и старый js/app.js, и новый
app.js. Эти scripts проверены синтаксически; installer actions не запускались.
Native EXE/MSI/PKG и реальные Windows WebView/Cocoa проверки остаются этапом 9.
Python wheel проверяет backend static adapter, а не заменяет frozen frontend bundle.

## Проверки переноса

tests/unit/frontend-structure.test.mjs проверяет локальные imports, независимость shared,
HTML assets, порядок ранней темы и CSS imports. Прежний lifecycle тест импортирует
все features/shared без DOM, включая новую подпапку i18n. Node-контракты проверяют
ключи/параметры RU/EN и освобождение подписок. Tests/test_frontend_structure.py
проверяет redirects, query/HEAD, MIME, canonical bytes и невозможность выхода за корень.
Полный all-run включает все прежние 16 browser suites: темы до app startup,
языки/редакторы, повторный start/stop и cleanup остаются обязательными.

Рабочий снимок этапа 5: storage/architecture-stage6/before.zip и before-sha256.json.
Карта 58 переносов: moves.json в том же каталоге. Первоначальная migration-map.csv
сохранена как исторический baseline; дополнительные пути общих переводов уточнены
в карте этапа 6. Аудит bytes: relocation-result.json; HTTP/native: contracts-result.json.
Итоговые результаты: [план](STRUCTURE-MIGRATION-PLAN.md) и
[машинный отчёт](architecture/frontend-stage6-verification.json).

Итог этапа 6: все 20 групп полного последовательного прогона успешны — 559 Python
passed, 1 Cocoa skipped, 77 Node и все 16 browser suites. Все прежние Python/Node
сценарии сохранены. Целевые наборы пересекаются с полным прогоном.
