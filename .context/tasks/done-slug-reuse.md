---
title: "workflow.sh done скрывает раннюю задачу с тем же slug"
status: rejected
priority: 20
created: 2026-12-22
milestone: factory-project
---

# workflow.sh done скрывает раннюю задачу с тем же slug

Находка code-review задачи `done-duplicate-close`. `workflow.sh done` показывает
каждый slug один раз, в самом новом коммите закрытия. Если новая карточка получила
slug уже закрытой задачи, вывод показывает только новое закрытие. Раннее закрытие
пропадает из `workflow.sh done`, `/retro` и `/report`.

Пример: карточку `fix-login` закрыли в марте. В ноябре создали новую карточку
`fix-login` и закрыли ее. `workflow.sh done` показывает только ноябрьскую строку.

## Варианты

- `/task` отказывает в slug, который есть в `workflow.sh done`.
- `workflow.sh done` убирает только повтор закрытия, например повтор в соседних
  коммитах закрытия.
- Правило в `.claude/rules/artifacts.md`: slug не используется повторно.

## Reason

2026-12-28, `/roadmap`, оценка усложнения: случая не было. Правило «slug не используется
повторно» есть в `/roadmap`.
