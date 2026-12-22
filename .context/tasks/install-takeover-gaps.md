---
title: "Установка поверх старого workflow: docs/, ветка обновления, свои файлы"
status: in-progress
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

## Решения владельца

- 2026-12-22: задача идет первой в цепочке runner вместе с
  `runner-deliver-attempt`.

Готово, когда установка с `--take-over` в копию проекта с сайтом в `docs/` на ветке
задачи спрашивает место ADR, создает ветку обновления от ветки интеграции, а агент
предлагает замены по таблице вместо вопроса «что свое».

## Plan

### Context

`scripts/install.sh` ставит шаблон (сценарии 1 и 2), обновляет его по манифесту и
переводит старый workflow (`--take-over`). Установка в mcp-gateway показала 5
пробелов (`## Находки`). План закрывает их в установщике, тестах и документах
установки.
Depends on: –

### What to implement

1. Место ADR и продукта. Функция `settle_docs_paths` в `install.sh` задает
   `DECISIONS_DIR` и `PRODUCT_FILE`:
   - `contribution` – `none` для обоих, переменные не действуют;
   - `own-oss` – `DECISIONS_DIR=code/docs/decisions`, действует только
     `WT_PRODUCT_FILE`;
   - `--take-over` – значение `workflow.conf` проекта остается; переменная задает
     только отсутствующий ключ;
   - иначе переменная `WT_DECISIONS_DIR` / `WT_PRODUCT_FILE`;
   - если значения нет и найден генератор сайта: с `--yes` ошибка до любого
     изменения, ошибка называет `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`; без `--yes`
     вопрос с умолчанием `docs/decisions` и `docs/product.md`;
   - иначе умолчание `docs/decisions`, `docs/product.md`.
2. Проверка пути `check_rel_path <переменная> <путь>`: ошибка для пустого,
   абсолютного пути, компонента `..`, `.` или пустого компонента, `.git` первым
   компонентом, символов вне `A-Za-z0-9._/-`, пути вне проекта через символическую
   ссылку (ближайший существующий предок по `pwd -P`). `PRODUCT_FILE` внутри
   `DECISIONS_DIR` – ошибка. `CLAUDE.md`, `WORKFLOW.md`, пути внутри `.claude/` и
   `.context/` – ошибка. Ошибка называет переменную. Значение `workflow.conf`
   проекта проходит ту же проверку; `none` в нем значит «файл не копируется».
3. Поиск генератора сайта `find_docs_site`: `mkdocs.yml`, `mkdocs.yaml`,
   `zensical.toml`, `docusaurus.config.{js,ts,mjs,cjs}`, `book.toml`,
   `docs/conf.py`, `docs/source/conf.py`, `.vitepress/`, `docs/.vitepress/`,
   `hugo.{toml,yaml,json}`, `_config.yml`, `docs/_config.yml`,
   `antora-playbook.yml`, `.readthedocs.{yaml,yml}`. Результат – имя найденного
   файла, оно идет в вопрос и в ошибку.
4. `prepare_template` переносит `docs/decisions/` и `docs/product.md` шаблона в
   отдельное дерево `$DOCS_SRC` по путям `DECISIONS_DIR` и `PRODUCT_FILE` и пишет оба
   ключа в `workflow.conf` шаблона. `copy_missing` принимает корень дерева; новая
   установка и `--take-over` копируют недостающие файлы из `$DOCS_SRC`. Путь
   отмены `--take-over` (`UNDO_PATHS`) включает оба пути целиком. Обновление
   берет оба ключа из `workflow.conf` проекта, без ключа – умолчание.
5. Ветка обновления от ветки интеграции. Функция `goto_base` после `plan_git`:
   - ветка интеграции: `main`; `dev` при `BRANCH_MODEL=dev`, если ветка `dev` есть
     локально или в `origin`;
   - при `MERGE_MODE=pr` и `origin`: `git fetch origin`, основа
     `origin/<ветка>`; сбой `fetch` – предупреждение и локальная ветка;
   - при `local`: локальная ветка, без нее – `origin/<ветка>`;
   - ветки интеграции нет ни локально, ни в `origin` (проект на `master`) –
     основа текущая ветка, отчет предупреждает;
   - `goto_base` запоминает исходную ветку (или SHA при detached HEAD) до
     перехода; `start_changes` ее не перезаписывает; отчет и команда отмены в
     `cleanup` берут ее;
   - текущая ветка равна ветке обновления – основа текущая ветка (повторный
     запуск на ветке обновления);
   - если основа отличается от `HEAD`, установщик переходит на нее (`checkout
     --detach`); ветку обновления создает `start_changes` от основы;
   - ошибка или «Nothing to update» после перехода возвращают исходную ветку
     (`cleanup`).
   В `update_workflow` манифест и остальные ответы читаются после перехода. В
   `take_over` после перехода идут `resolve_old_paths`, `CODE_REPO` и
   остальные ключи, `settle_docs_paths`. Ключи `PROFILE`, `BRANCH_MODEL`,
   `MERGE_MODE` выбирают основу и читаются до перехода, на текущей ветке:
   исключение из правила «файлы старого workflow – в состоянии ветки
   интеграции». После перехода установщик снова проверяет манифест (обновление)
   или старый workflow (`--take-over`) на основе. Если их нет – ошибка с именем
   основы и возврат на исходную ветку.
6. Отчет `commit_report` называет основу: `Committed on <ветка> (from <основа>)`, и
   исходную ветку, если она другая: `<ветка> is not changed`.
7. `--take-over` при `COMMIT=true` убирает `.context/status.md` из индекса
   (`git rm --cached`), если файл там есть; файл остается на диске; отчет называет
   его.
8. Вопрос о месте ADR и продукта в интерактивной новой установке
   (`ask_answers`) – только при найденном генераторе и без переменных.
9. Тесты: `scripts/tests/install-agent.sh` и `scripts/tests/install-update.sh`.
10. Документы: `INSTALL.md`, `SETUP.md`, `template/WORKFLOW.md` (раздел
    обновления), `.context/blueprint.md`, комментарии `DECISIONS_DIR` и
    `PRODUCT_FILE` в `template/.claude/workflow.conf`, сообщение о `docs/` в
    `scripts/uninstall.sh`.

### Files

Edit:

- `scripts/install.sh` – пункты 1–8
- `scripts/tests/install-agent.sh` – пути ADR и продукта (сценарий 2 с `--yes`),
  ошибочные пути, генератор сайта с `--yes` и с вопросом без `--yes`,
  `--take-over` с ветки задачи, `status.md`, возврат ветки при ошибке
- `scripts/tests/install-update.sh` – обновление с ветки задачи, основа
  `origin/main` при `pr`, основа `dev`, ветка обновления занята при запуске с
  ветки задачи
- `.context/blueprint.md` – описание установщика
- `template/.claude/workflow.conf` – комментарии `DECISIONS_DIR`, `PRODUCT_FILE`
- `scripts/uninstall.sh` – сообщение о документах проекта
- `INSTALL.md` – сценарий 3: генератор сайта, переменные, чистая работа до
  установки, таблица `v1` → шаблон, `.context/history/done.md`
- `SETUP.md` – таблица переменных, ветка обновления от ветки интеграции, генератор
  сайта
- `template/WORKFLOW.md` – ветка обновления от ветки интеграции

### Constraints

- Ни одна ошибка переменной или пути не меняет проект: проверка идет до
  `start_changes`, переход на основу откатывает `cleanup`.
- Ветка задачи не меняется: ни `reset`, ни `commit` на ней.
- Скрытый workflow и devmeta-профили: без ветки обновления и без перехода, как
  сейчас.
- `template/` сохраняет плейсхолдеры.
- Существующие тесты не ослабляются.

### Verification

- `bash scripts/tests/install-docs.sh`, `install-agent.sh`, `install-update.sh`,
  `workflow-done.sh`, `workflow-finish-merge.sh`, `python3 scripts/tests/test_runner.py`
  проходят.
- Новый случай: копия проекта с `zensical.toml` на ветке задачи, `--take-over --yes`
  без переменных – ошибка с `WT_DECISIONS_DIR`, проект не изменился; с
  `WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=PRODUCT.md` – ветка обновления от `main`,
  коммит задачи не в ней, `workflow.conf` содержит оба пути.
- После `--take-over` `git ls-files .context/status.md` пуст, файл на диске.
- Сценарий 2 с `WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=PRODUCT.md`: файлы по этим
  путям, `docs/` не создана.
- `bash -n scripts/install.sh`.

### Changes along the way

- `/check-plan`: 12 замечаний приняты; ветка `master` без `main` – основа текущая
  ветка с предупреждением, а не ошибка: обновление таких проектов работает, как
  раньше.
- Набор символов пути `A-Za-z0-9._/-`, части без ведущего `-`: значение идет в
  `workflow.conf`, который читает bash, и в аргументы `mkdir` и `cp`.
- Путь через существующий файл, `DECISIONS_DIR` – файл, `PRODUCT_FILE` – папка,
  `PRODUCT_FILE` равен `DECISIONS_DIR` или содержит его – ошибка до изменений
  (`/code-review`).
- Переход на основу останавливается, если основа отслеживает игнорируемый файл
  рабочего дерева: `git checkout` перезаписал бы его без вопроса (`/code-review`).
- Сбой `git fetch` при `MERGE_MODE=pr` – основа локальная ветка, а не устаревшая
  `origin/<ветка>`.
- `scripts/uninstall.sh` называет сохраненные ADR и продукт по `workflow.conf`, а
  не `docs/`.
- `--take-over` убирает из индекса только `.context/status.md`, как требует
  карточка. Другие игнорируемые шаблоном файлы (`*.accept.sh`, `run/*.log`) он не
  трогает: `/simplify` предложил общее правило, оно меняет поведение шире задачи.

## ADR candidates

- Основа ветки обновления – ветка интеграции, а не текущая ветка; ключи
  `PROFILE`, `BRANCH_MODEL`, `MERGE_MODE` читаются на текущей ветке.
- Место ADR и продукта задается при установке; сайт документации в проекте
  требует явного ответа.

