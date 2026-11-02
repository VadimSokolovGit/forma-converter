# Организация тестов после этапа 7

```text
tests/
  conftest.py                 только markers, basetemp и явные collect_ignore
  unit/                       Python contracts и все Node *.test.mjs
  integration/
    conftest.py               web client и PNG только для integration
    test_*.py                 API, файлы, движки, процессы, платформы и совместимость
    frozen/                   явные smoke CLI для готового EXE/app
  browser/
    test-*-ui.cjs             16 самостоятельных browser suites
    test-format-preview.cjs   helper основного сценария
    test-wide-layout.cjs      helper основного сценария
    support/
      ui-test-runtime.cjs     запуск, readiness, закрытие server/browser
      ui_test_server.py      изолированные данные и генераторы UI fixtures
  installer/
    test_installer_layout.py  pytest-контракты разбиения исходных данных
    test-*.ps1                явные Windows lifecycle программы
    macos/                    явная проверка PKG в disposable runner
  fixtures/
    jobs.py                   submit, wait_job, result_bytes
    ocr_fixture.py            генератор скана
    pdf_layout_fixture.py     генератор PDF
    spreadsheets.py           общая XLSX fixture
    photos.py                 общая EXIF/ICC fixture
```

## Что разделено

Root conftest не загружает app.main/FastAPI/Pillow/config или очередь. Integration
client лениво вызывает public create_app для каждого контекста и закрывает lifespan.
Unit collection проверяется отдельным Python-процессом, где импорты app/API/native,
bootstrap, тяжёлых библиотек, engines и workers блокируются. Common helper modules
больше не импортируются из conftest или из другого test_*.py.

Чистые model tests отделены от чтения сохранённого профиля: прежний storage case
находится в integration/test_settings_compatibility.py. API-version case из metadata
находится в integration/test_release_version.py; сами assertions сохранены.
Metadata, ключи ошибок, model contracts и новые discovery guards находятся в unit.
Смешанные web/native, filesystem и architecture subprocess cases остаются integration.
Source layout installer-контракты автоматически проверяются, lifecycle — только явно.

## Discovery и команды

Стабильный runner — tools/test.py и tools/check.ps1. Полный Python передаёт pytest
явный tests, unit — tests/unit, integration — tests/integration и tests/installer.
Node обнаруживает все tests/unit/*.test.mjs. Config/test-suites.json содержит пути
от корня проекта; browser runtime/server вычисляют root с новой глубины и запускают
те же fixtures, а не вторую копию серверного кода. 16 browser suites регистрируются
ровно по одному разу; два browser helper-модуля выполняются основным сценарием.

Pytest collect_ignore исключает integration/frozen и installer/macos из обычного
collection. Norecursedirs не допускает обход tools/storage/build/dependency cache
при запуске с внешним -c. Старые tools/test_macos.py и test_macos_installer.py
теперь CLI delegates, не отдельные pytest-тесты. Разделение не объявляет frozen
или installer проверки выполненными.

Старые tools smoke/browser/installer команды сохранены как короткие обёртки.
Внутренние вызовы и workflows используют canonical tests paths. Python/CJS wrappers
проверяются на инертных целях: аргументы (включая пробелы/Unicode) и exit status.
PowerShell wrappers проверяются на инертных целях с прежним param contract и switch
параметрами. Эти проверки не запускают установленную Forma или installer lifecycle.

Файлы в tools/build/packaging/diagnostics относятся к следующему этапу 8:
в данном поручении переносились только сами тесты, test support и связанные references.
App runtime и frontend bytes сохраняются; в pyproject меняются только правила
pytest discovery, в 5 locks — digest manifest. Версия и зависимости остаются прежними.

## Доказательства и ограничения

До переноса сохранены 636 файлов в storage/architecture-stage7/before.zip и
before-sha256.json. Карта 119 переносов — moves.json; исходная CSV карты этапа 1
сохранена как baseline. Два mixed cases имеют отдельное явное соответствие.
Каждый прежний Python case сопоставляется с новым полным ID по его месту и точному
имени/param ID; Node имена и состав browser suites сверяются без потерь.

Первый collect-only нашёл прежние 560 кейсов, но дал две ошибки compatibility
aliases в tools; область сбора исправлена до полного прогона. Первые Ruff checks
выявили забытый import io после выделения XLSX fixture и длинную строку macOS CLI;
они исправлены. Первый PowerShell probe сравнивал JSON SwitchParameter с bool;
проверка нормализует IsPresent, forwarding отдельно подтвердился. Это не скрытые
успешные первые запуски.

Проверки исходников/browser и синтаксиса CLI не подтверждают native EXE/MSI/PKG,
Cocoa/WebView или установку/обновление/удаление. Для этого нужны этап 9 и явно
доступная disposable система. Cocoa source-тест на Windows пропускается.
Итоговые результаты — [план](STRUCTURE-MIGRATION-PLAN.md) и
[машинный отчёт](architecture/tests-stage7-verification.json).

Итог этапа 7: все 20 групп полного последовательного прогона успешны — 561 Python
passed, 1 Cocoa skipped, 77 Node и 16 browser suites. Все 560 прежних Python кейсов
явно сопоставлены после переноса, Node имена сохранены. Отдельно unit runner —
36 passed, targeted integration — 40 passed; эти наборы пересекаются с полным.
