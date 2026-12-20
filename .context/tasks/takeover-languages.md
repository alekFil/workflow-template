---
title: "--take-over берет языки из CLAUDE.md проекта"
status: next
priority: 32
created: 2026-12-19
milestone: template-base
---

# --take-over берет языки из CLAUDE.md проекта

При переезде iteach-academy 2026-12-18 `--take-over --yes` записал в манифест
английские языки по умолчанию. В `CLAUDE.md` проекта языки были другие.

Нужно: `--take-over` берет языки общения, контекста и комментариев из `CLAUDE.md`
проекта. Если их там нет, `--yes` требует `WT_*_LANG` и без них останавливается с
понятной ошибкой.

Готово, когда `--take-over --yes` в проекте с `Communication: Russian` в
`CLAUDE.md` пишет в манифест русский язык общения.
