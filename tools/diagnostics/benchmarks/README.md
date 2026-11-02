# Измерение скорости

Запускайте из корня проекта:

```powershell
.venv/Scripts/python.exe tools/diagnostics/benchmarks/benchmark-conversion.py
.venv/Scripts/python.exe tools/diagnostics/benchmarks/benchmark-batch.py
```

Первый скрипт создаёт синтетическое изображение и измеряет конвертацию, предпросмотр и ZIP. Второй сравнивает отдельные запуски и пакетный обработчик. Нужна готовая desktop-сборка в `release/desktop/Forma/`.

Данные создаются в `storage/performance-audit/`. После завершения измерений эту папку можно удалить. Сохранённые результаты предыдущего сравнения находятся в `docs/reports/performance/`.
