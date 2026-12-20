---
title: "Runner начинает задачу от любой ветки, а не только от main"
status: next
priority: 1
created: 2026-12-20
milestone: factory-remote
---

# Runner начинает задачу от любой ветки, а не только от main

Runner берет базу задачи только от интеграционной ветки (`main` или `dev`). Пакет
задач, повтор от прошлой попытки и проверка скрипта на ветке агента требуют другой
базы. Эту возможность используют `lead-batch-one-mr`, `runner-save-attempt` и
`runner-accept-only`, поэтому она идет первой.

Случаи пилота (iTeach, 2026-12-18–19):

- `session-tab-copies` зависела от `session-tabs` (MR 192). Runner не может начать
  задачу от ветки `session-tabs`. Лидер ждал слияния около 2,5 часа, и задача не была
  сделана к возвращению владельца.
- Лидер сохранил попытку в `attempt/touch-menu-long-press-1`, но повтор начался с
  нуля: Runner не умеет начинать от этой ветки.

## Нужно

- Runner принимает базу задачи аргументом: интеграционная ветка (по умолчанию, как
  сейчас), ветка принятой задачи или ветка попытки `attempt/*`. Пример:
  `runner.py session-tab-copies --base feature/session-tabs`.
- Проверки «до» и «после» (`RUNNER_CHECK` и скрипт приемки) Runner считает от этой
  базы, а не от `main`.
- `result.json` называет базу.
- Правка обоих слоев: `.claude/scripts/runner.py` и
  `template/.claude/scripts/runner.py`, справка о Runner в `WORKFLOW.md`.

Вне задачи: пакет в `/lead` и один MR (`lead-batch-one-mr`), сохранение попытки
(`runner-save-attempt`).

Готово, когда задача, запущенная с `--base` от ветки другой задачи, получает ее
изменения в начале работы, проверки «до» идут на этой ветке, а `result.json`
называет базу.
