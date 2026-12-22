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
   `INSTALL.md` не проверяет `docs/` и не спрашивает место. → install-takeover-gaps
2. `start_changes` в `scripts/install.sh` создает `feature/workflow-update-<дата>`
   от текущего `HEAD`. Владелец был на ветке задачи `feature/g014-gateway-sign`, и
   ветка обновления унесла бы коммиты задачи. → install-takeover-gaps
3. Сценарий 3 не знает соответствия файлов старого workflow (`v1`) и шаблона.
   Агент спросил владельца про `technical-text-style.md`,
   `skills/project/rules/dash-conventions.md`, свой `/close` с GitLab и отличия
   `/summary` и `/go`. → install-takeover-gaps
4. Установщик добавляет `.context/status.md` в `.gitignore`, но файл старого
   workflow остается в git. → install-takeover-gaps
5. Сценарий 3 не говорит, что делать с `.context/history/done.md` старого
   workflow. `workflow.sh done` не видит задачи, закрытые до установки: у них нет
   `Closes-Task:`. → install-takeover-gaps

## Что изменить

### Место ADR и продукта

- `scripts/install.sh` принимает `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`: путь
  относительно корня проекта. Значение задает `DECISIONS_DIR` и `PRODUCT_FILE` в
  `.claude/workflow.conf`. Файлы шаблона `docs/decisions/README.md` и
  `docs/product.md` идут по этим путям, а не в `docs/`.
- Переменные действуют при обычной установке (сценарии 1 и 2) и при
  `--take-over`. При `--take-over` значения из `workflow.conf` проекта остаются, как
  сейчас; переменная задает только ключ, которого у проекта нет.
- Абсолютный путь, путь с `..` и путь вне проекта – ошибка до любого изменения.
  Ошибка называет переменную.
- Установщик ищет генератор сайта документации: `mkdocs.yml`, `zensical.toml`,
  `docusaurus.config.*` и другие известные (Sphinx, mdBook, VitePress, Hugo и т.п. –
  список выбери сам). Если генератор найден, а место ADR и продукта не задано ни в
  `workflow.conf` проекта, ни переменными:
  - с `--yes` установщик останавливается до любого изменения; ошибка называет
    `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`;
  - без `--yes` установщик спрашивает оба пути, по умолчанию предлагает
    `docs/decisions` и `docs/product.md`.
- Без генератора сайта поведение прежнее: `docs/decisions`, `docs/product.md`,
  без вопроса. Папка `docs/` без генератора – не сайт.
- В профиле `contribution` ADR и продукта нет (`none`), переменные там не действуют.
  В `own-oss` действует только `WT_PRODUCT_FILE`.

### Ветка обновления

- Обновление и `--take-over` создают `feature/workflow-update-<дата>` от ветки
  интеграции, а не от текущей ветки. Ветка интеграции – по
  `.claude/rules/branching.md`: `main` при `trunk`, `dev` при `dev`; если ветки
  `dev` еще нет – `main`. При `MERGE_MODE=pr` и наличии `origin` основа –
  `origin/<ветка>` после `git fetch`.
- Ветка задачи, с которой запущен установщик, не меняется. Ее коммиты не попадают
  в ветку обновления.
- Файлы старого workflow установщик читает в состоянии ветки интеграции.
- Отчет установщика называет основу ветки обновления.

### Прочее

- `--take-over` убирает `.context/status.md` из индекса git, если файл там есть.
  Файл остается на диске.
- `INSTALL.md`, сценарий 3:
  - агент ищет генератор сайта в проекте и спрашивает владельца место ADR и
    продукта; таблица переменных называет `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`;
  - перед установкой агент просит владельца закончить или закоммитить работу;
  - таблица «файл `v1` – замена в шаблоне – куда свое». Строки минимум:
    `technical-text-style.md`, `skills/project/rules/dash-conventions.md`, свой
    `/close`, `/summary` и `/go`, `.context/to-do.md`, `.context/decisions.md`,
    `.context/history/done.md`. Свое поведение workflow идет в
    `.claude/rules/project-workflow.md`, свои правила продукта – в `.claude/rules/`;
  - правило для `.context/history/done.md`: файл остается в проекте как архив
    задач до установки, агент его не переписывает. `workflow.sh done` показывает
    только задачи после установки.
- `SETUP.md`: таблица переменных называет `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`.

## Что остается

- Установка без генератора сайта: файлы и значения `workflow.conf` прежние.
- Обновление и `--take-over` на ветке интеграции: ветка обновления, один коммит,
  как сейчас.
- Скрытый workflow (`.git/info/exclude`) и devmeta-профили: без ветки обновления,
  как сейчас.
- Отказ на грязном дереве и на ошибочных путях `--take-over`.

## Вне задачи

- Перенос `.context/decisions.md` в ADR и `to-do.md` в карточки: это делает агент
  установки по `INSTALL.md`, установщик их не трогает.
- Свой `/close` проекта с GitLab: карточка `install-hosting-self-hosted`.
- Сохранение локальных правок при обновлении: карточка `update-local-changes`.

## Прогон 1 (2026-12-22)

Работа лежит в `attempt/install-takeover-gaps-1`, повтор идет с нее. Ошибка
прогона: установщик отклоняет `WT_DECISIONS_DIR=.context/decisions` («must not point
into .git or the workflow files»). Карточка такой запрет не задает. `.context/` –
допустимое место ADR и продукта: в mcp-gateway ADR предлагались именно в
`.context/decisions`. Ошибка только для путей из раздела «Место ADR и продукта»
(абсолютный, с `..`, вне проекта). Можно запретить `.git` и пути, которыми владеет
шаблон (`.claude/`, `CLAUDE.md`, `WORKFLOW.md`), но не `.context/`.

## Решения владельца

- 2026-12-22: задача идет первой в цепочке runner вместе с
  `runner-deliver-attempt`.

Готово, когда установка с `--take-over` в копию проекта с сайтом в `docs/` на ветке
задачи спрашивает место ADR, создает ветку обновления от ветки интеграции, а агент
предлагает замены по таблице вместо вопроса «что свое».
