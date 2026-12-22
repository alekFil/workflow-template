---
title: "Сохраненные проверки шаблона в отдельной папке"
status: next
priority: 40
created: 2026-12-22
milestone: factory-remote
depends: test-trust
---

# Сохраненные проверки шаблона в отдельной папке

После `test-trust` runner защищает файлы из `KEPT_CHECKS`. В этом репозитории
сохраненные проверки приемок лежат вперемешку с юнит-тестами в
`scripts/tests/test_runner.py`, поэтому ключ `KEPT_CHECKS` пустой.

## Что сделать

- Вынести проверки из `test: keep the acceptance of <slug>` в отдельные файлы
  папки, например `scripts/tests/kept/`.
- `RUNNER_CHECK` запускает и эту папку.
- `KEPT_CHECKS` этого репозитория указывает на папку.

Готово, когда прогон агента, который меняет файл из `scripts/tests/kept/`, runner
отклоняет статусом `kept-check-changed`.
