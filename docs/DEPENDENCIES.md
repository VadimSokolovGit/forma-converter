# Зависимости и версия

Прямые Python-зависимости объявляются только в `src/backend/pyproject.toml`.
Группы `dev` и `desktop` дополняют основной набор. Существующие файлы
`requirements.txt`, `requirements-dev.txt`, `requirements-desktop.txt` и
`requirements-macos.txt` генерируются для совместимости с pip и старыми командами.
Не редактируйте их вручную.

Проверенное воспроизводимое окружение: CPython 3.12. Полные lock-файлы содержат
точные версии всех зависимостей и SHA256 дистрибутивов:

| Файл в requirements/ | Назначение |
| --- | --- |
| requirements-runtime-lock.txt | Windows x64, сайт и конвертация |
| requirements-lock.txt | Windows x64, основной набор и тесты |
| requirements-desktop-lock.txt | Windows x64, тесты и десктопная сборка |
| requirements-macos-arm64-lock.txt | macOS 15+, Apple Silicon, тесты и сборка |
| requirements-macos-x86_64-lock.txt | macOS 15+, Intel, тесты и сборка |

Intel macOS сохраняет rawpy 0.25.1; остальные целевые платформы используют
0.27.1. Windows включает pywin32/pythonnet, macOS — нативные PyObjC frameworks.
Движки OCR, RAW, SVG, PDF, архивов и Pandoc остаются в основном наборе.
Внешние LibreOffice/Calibre и OCR-модели подготавливаются существующими tools.

После изменения манифеста:

```powershell
.venv/Scripts/python.exe -m pip install --target storage/dependency-tools uv==0.13.6
.venv/Scripts/python.exe tools/build/sync_dependencies.py --lock all --uv storage/dependency-tools/bin/uv.exe
.venv/Scripts/python.exe tools/build/sync_dependencies.py --check
```

На macOS можно установить ту же версию uv в отдельное служебное окружение и
передать его исполняемый файл через `--uv`. Генератор задаёт Python 3.12 и
конкретную целевую платформу, не подменяет платформенные маркеры окружением хоста.
Существующие lock-файлы сохраняют уже разрешённые транзитивные версии.
Обновления библиотек выполняются отдельным изменением с повторной проверкой.
Проверка `--check` не использует сеть: сверяет производные входные файлы и
отпечаток манифеста в каждом lock-файле. Сами установки проверяют хеши пакетов.

Установка Windows для разработки и сборки:

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install --require-hashes -r requirements/requirements-desktop-lock.txt
.venv/Scripts/python.exe -m pip check
```

На macOS используется соответствующий архитектуре `requirements-macos-*-lock.txt`.
Разрешение macOS-зависимостей на Windows не заменяет нативную установку и тесты:
они выполняются заданием macOS CI. Диапазон Python в манифесте сохраняет прежний
контракт; готовые lock-файлы и CI относятся к 3.12. `setup.ps1` предпочитает 3.12
и использует runtime-lock; при другом интерпретаторе сообщает о переходе на
прямые зависимости без обещания воспроизводимого окружения.

Единственная версия приложения находится в `src/backend/infrastructure/VERSION`.
API и `desktop.py --version` читают её через `app.version`, setuptools включает
её в metadata и wheel, оба PyInstaller spec включают файл в приложение.
Python-tools читают её через `tools/build/project_metadata.py`, PowerShell — напрямую.
Версия обычного MSI должна совпадать с этим файлом; отдельные тестовые MSI могут
иметь искусственную версию для проверки обновлений. Старые номера в именах
baseline установщиков обозначают сохранённые исходные версии для upgrade-тестов.
Создание wheel для проверки metadata не собирает десктоп или установщик.
