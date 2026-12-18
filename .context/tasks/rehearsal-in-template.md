---
title: "/run-script и /rehearsal в шаблоне: стенд, выкат и откат"
status: next
priority: 1
created: 2026-12-18
milestone: factory-project
---

# /run-script и /rehearsal в шаблоне: стенд, выкат и откат

Владелец 2026-12-18: «rehearsal для меня лично очень полезный скилл, я хочу все
проекты вести со стендом и выкатом, а отдельного qa у меня нет, чтобы проверять все
на тесте».

Образец – комплект из `omle-platform` (`dev@1a44f80`): владелец прислал архив
`~/rehearsal-kit.tar.gz`. Скиллы в формате `v1`: `.claude/skills/meta/cc-run-script.md`,
`cc-rehearsal.md`, команды `/run-script`, `/rehearsal`, каркас `run/`, факты стенда в
`.claude/skills/project/run-stand.md`, фрагменты для `CLAUDE.md`, `/dev`, `/close`.

## Что меняется

- `/run-script` и `/rehearsal` – скиллы обоих слоев в формате
  `.claude/skills/<name>/SKILL.md`.
- Скиллы не называют проект. Факты стенда – машины, `.env`, состояние prod,
  тест-кейсы – в файле проекта, которого нет в манифесте, например
  `.claude/rules/project-stand.md`. `update` его не трогает.
- Каркас `run/` (`run_<os>.sh`, `stand/`, `checks/`) создает скилл при первом запуске:
  это код проекта, не файл шаблона.
- Понятия без привязки к `omle-platform`: состояние prod, runbook, база на образах
  prod, регрессия против базы, проверки `run/checks/`, откат. `docker compose`,
  SQL-конфигурация и `deploy/config/<ver>/` – пример, не правило.
- `/dev`: новое поведение на запущенном приложении – файл в `run/checks/` в той же
  ветке. `/close`: напоминание, если ветка меняет поведение, а `run/checks/` не
  тронут.
- `WORKFLOW.md`, `README.md`, перечни скиллов – новые команды.

## Вне задачи

- Перенос приемки Runner в постоянные проверки – `acceptance-to-checks`.
- Перевод `omle-platform` на новый формат.
