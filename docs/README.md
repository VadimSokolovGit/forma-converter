# Документация Forma

| Файл | Что внутри |
|---|---|
| [DESKTOP.md](DESKTOP.md) | Установка, запуск и сборка приложения Windows |
| [CODE-MAP.md](CODE-MAP.md) | Карта очереди, истории и контроллеров интерфейса |
| [INSTALLER-TESTING.md](INSTALLER-TESTING.md) | Проверка установки, обновления и удаления в отдельной Windows |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Устройство проекта и основные модули |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Рабочий цикл и добавление форматов, настроек и функций |
| [TESTING.md](TESTING.md) | Unit/integration/browser/installer группы, команды и CI |
| [DEPENDENCIES.md](DEPENDENCIES.md) | Единственные источники зависимостей/версии и платформенные locks |
| [Каталог tools](../tools/README.md) | Инструменты по сборке, упаковке, проверкам и диагностике |
| [REFACTOR-PLAN.md](REFACTOR-PLAN.md) | Требования, выполненные этапы, проверки и ограничения |
| [VERIFICATION-1.2.24.md](VERIFICATION-1.2.24.md) | Итоговые проверки Windows/macOS версии 1.2.24 и ограничения |
| [CONVERTERS.md](CONVERTERS.md) | Готовые движки, GitHub-репозитории, версии и лицензии |
| [PERFORMANCE-AUDIT.md](PERFORMANCE-AUDIT.md) | Причины замедления, измерения и выполненные оптимизации |
| [VERIFICATION.md](VERIFICATION.md) | Исторические итоги проверок 1.2.7 |
| [RESEARCH.md](RESEARCH.md) | Первоначальное исследование готовых решений |

- `images/` — снимки интерфейса, на которые ссылается документация.
- `reports/1.2.7/` — исторические итоговые отчёты версии 1.2.7.
- `reports/performance/` — сохранённые числовые результаты сравнения скорости.
- `marketing/` — обложка для Кворка и описание её генерации.

Временные документы, тестовые профили и старые установщики удалены. Для повторной проверки используйте скрипты в `tools/` и тесты в `tests/`.
