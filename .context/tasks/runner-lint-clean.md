---
title: "Линтеры проекта не проверяют .claude/, runner.py чистый для ruff"
status: next
priority: 34
created: 2026-12-19
milestone: factory-project
---

# Линтеры проекта не проверяют .claude/, runner.py чистый для ruff

При переезде рабочего проекта на шаблон 2026-12-18 ruff проекта упал на
`.claude/scripts/runner.py`. Файлы шаблона не принадлежат коду проекта, и линтер
проекта их не проверяет.

Нужно:

- `INSTALL.md`: агент исключает `.claude/` из линтеров проекта (ruff, eslint и
  другие), если линтер его видит.
- `runner.py` обоих слоев: исправить ruff I001 (порядок импортов) и два B905
  (`zip` без `strict=`), чтобы файл проходил и строгую настройку.

Готово, когда `ruff check --select I,B` на `runner.py` обоих слоев проходит, а
`INSTALL.md` называет исключение `.claude/`.

## Находки

1. 2026-12-21, mcp-gateway: ruff проекта дал 113 замечаний на `runner.py`, проверка
   таблиц Markdown проекта упала на `<DECISIONS_DIR>/README.md`, который генерирует
   `workflow.sh adr-index`. Нужно: `INSTALL.md` исключает из проверок проекта и
   `.claude/`, и генерируемые файлы шаблона. → runner-lint-clean
