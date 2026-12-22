---
title: "Повтор с попытки закрытой задачи дает второй Closes-Task"
status: next
priority: 10
created: 2026-12-22
milestone: factory-project
---

# Повтор с попытки закрытой задачи дает второй Closes-Task

Находка пакета 2026-12-22, задача `install-takeover-gaps`. Прогон 1 закрыл задачу в
песочнице (`/close`), но кончился `check-failed`. Попытка
`attempt/install-takeover-gaps-1` унесла коммит закрытия. Повтор с
`--base attempt/...` вернул карточку первым коммитом и закрыл задачу второй раз. В
`main` два коммита `Closes-Task: install-takeover-gaps` (`03a2398`, `e5bd0bc`), и
`workflow.sh done` показывает задачу дважды.

## Что решить

- `workflow.sh done` показывает задачу один раз: по последнему коммиту закрытия.
- Или: повтор с попытки, в которой задача уже закрыта, не делает второго закрытия.
