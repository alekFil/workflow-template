---
title: "Установка поверх старого workflow: docs/, ветка обновления, свои файлы"
status: next
priority: 4
created: 2026-12-21
milestone: template-base
---

# Установка поверх старого workflow: docs/, ветка обновления, свои файлы

Установка шаблона в mcp-gateway 2026-12-21 (сценарий 3, `--take-over`). Агент
задал владельцу 4 вопроса. 3 вопроса показали пробелы `INSTALL.md` и
`scripts/install.sh`.

## Находки

1. `docs/` проекта занят сайтом документации (Zensical). `INSTALL.md` кладет ADR в
   `docs/decisions/` и продукт в `docs/product.md`, и они попадают на сайт.
   `INSTALL.md` не проверяет `docs/` и не спрашивает место. Нужно: агент ищет
   генератор сайта (`mkdocs.yml`, `zensical.toml`, `docusaurus.config.*` и другие)
   и спрашивает `DECISIONS_DIR` и `PRODUCT_FILE`; установщик принимает
   `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`. → install-takeover-gaps
2. `start_changes` в `scripts/install.sh` создает `feature/workflow-update-<дата>`
   от текущего `HEAD`. Владелец был на ветке задачи `feature/g014-gateway-sign`, и
   ветка обновления унесла бы коммиты задачи. Нужно: установщик создает ветку
   обновления от ветки интеграции (`origin/<branch>` при `MERGE_MODE=pr`) или
   останавливается на ветке задачи с понятной ошибкой. `INSTALL.md` говорит агенту:
   закончи или закоммить работу и перейди на ветку интеграции. → install-takeover-gaps
3. Сценарий 3 не знает соответствия файлов старого workflow (`v1`) и шаблона.
   Агент спросил владельца про `technical-text-style.md`,
   `skills/project/rules/dash-conventions.md`, свой `/close` с GitLab и отличия
   `/summary` и `/go`. У шаблона есть замены: `rules/technical-text-style.md`,
   `rules/text-conventions.md`, `/close` с push options GitLab. Нужно: таблица
   «файл `v1` – замена в шаблоне – куда свое» в `INSTALL.md`. Свое поведение
   workflow идет в `.claude/rules/project-workflow.md`, свои правила продукта –
   в `.claude/rules/`. Связано: `update-local-changes`. → install-takeover-gaps

Готово, когда установка с `--take-over` в копию проекта с сайтом в `docs/` на ветке
задачи спрашивает место ADR, создает ветку обновления от ветки интеграции, а агент
предлагает замены по таблице вместо вопроса «что свое».
