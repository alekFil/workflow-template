---
title: "SETUP.md: настройка веток на GitHub и GitLab"
status: next
priority: 16
created: 2026-11-28
---

# SETUP.md: настройка веток на GitHub и GitLab

Шаблон не настраивает хостинг, но режимы слияния зависят от его настроек.
Нужна справка: какие настройки совместимы с `BRANCH_MODEL` и `MERGE_MODE`.

Содержание:

| GitLab | GitHub |
| --- | --- |
| Push: No one | Ruleset: Require a pull request, запрет force push и удаления |
| Merge: ff-only | Require linear history и только Rebase and merge |
| Squash запрещен | Снять Allow squash merging |
| Pipelines не требовать | Не включать Require status checks |

- Приватный репозиторий на GitHub Free не поддерживает rulesets и branch
  protection: API возвращает HTTP 403.
- В GitHub нет слияния ff-only. «Rebase and merge» создает коммиты с новыми
  SHA, поэтому `git branch -d` не удаляет локальную ветку задачи. Подсказка в
  `/close` для режима `pr`: `git branch -D` после проверки, что pull request
  слит.
- Squash merge сохраняет трейлер `Closes-Task:` последней строкой, иначе
  `workflow.sh done` пропустит задачу (уже в `branching.md`, сослаться).

Защищенный `main` (из `protected-main-merge-mode`): `BRANCH_MODEL=trunk` с
`MERGE_MODE=local` несовместим с защитой `main` от push. `/close` сливает ветку в
`main` локально, а push владельца отклоняет защита: GitLab «Allowed to push: No one»,
ruleset GitHub «Require a pull request». В dev-модели проблемы нет, если `dev` не
защищен: задачи сливаются в `dev` локально, `dev` → `main` идет через pull request.

- `.claude/rules/branching.md`: если `main` защищен от push, выбери
  `BRANCH_MODEL=dev` или `MERGE_MODE=pr`.
- Подсказка установщика при выборе режима слияния: агент не знает о защите без API
  хостинга, выбор делает владелец.
- Оба слоя.

Связано: `pr-tool`.
