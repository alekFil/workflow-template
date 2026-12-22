---
title: "Хук передачи и порог сжатия при обновлении и take-over"
status: next
priority: 14
created: 2026-12-22
milestone: factory-remote
depends: lead-handoff-hook
---

# Хук передачи и порог сжатия при обновлении и take-over

Задача `lead-handoff-hook` добавила хук `SessionStart` и `autoCompactWindow` 400 000
только в новую установку `install.sh`. Проект, который получает шаблон через
`install.sh` в режиме обновления (`workflow.sh update`) или через `--take-over`,
получает скрипт `.claude/scripts/session-handoff.py`, но не получает хук в
`.claude/settings.json`.

## Что должно измениться

- Обновление и `--take-over` добавляют хук в `.claude/settings.json` по правилам
  новой установки: ключи проекта остаются, `autoCompactWindow` добавляется, только
  если его нет.
- Сводка обновления называет изменение `.claude/settings.json`.
- `uninstall.sh` убирает из своего файла проекта запись хука и `autoCompactWindow`,
  если ключ добавила установка. Сейчас установка не записывает в манифест, какие
  ключи она добавила, поэтому после `uninstall.sh` порог 400 000 остается в силе.
