---
title: "Runner начинает задачу от любой ветки, а не только от main"
status: in-progress
priority: 1
created: 2026-12-20
milestone: factory-remote
---

# Runner начинает задачу от любой ветки, а не только от main

Runner берет базу задачи только от интеграционной ветки (`main` или `dev`). Пакет
задач, повтор от прошлой попытки и проверка скрипта на ветке агента требуют другой
базы. Эту возможность используют `lead-batch-one-mr`, `runner-save-attempt` и
`runner-accept-only`, поэтому она идет первой.

Случаи пилота (iTeach, 2026-12-18–19):

- `session-tab-copies` зависела от `session-tabs` (MR 192). Runner не может начать
  задачу от ветки `session-tabs`. Лидер ждал слияния около 2,5 часа, и задача не была
  сделана к возвращению владельца.
- Лидер сохранил попытку в `attempt/touch-menu-long-press-1`, но повтор начался с
  нуля: Runner не умеет начинать от этой ветки.

## Нужно

- Runner принимает базу задачи аргументом: интеграционная ветка (по умолчанию, как
  сейчас), ветка принятой задачи или ветка попытки `attempt/*`. Пример:
  `runner.py session-tab-copies --base feature/session-tabs`.
- Проверки «до» и «после» (`RUNNER_CHECK` и скрипт приемки) Runner считает от этой
  базы, а не от `main`.
- `result.json` называет базу.
- Правка обоих слоев: `.claude/scripts/runner.py` и
  `template/.claude/scripts/runner.py`, справка о Runner в `WORKFLOW.md`.

## Решения

2026-12-20, решения лидера по запросу владельца (владелец подтвердил их «да»
перед прогоном):

- Ветку базы Runner ищет так: при `MERGE_MODE=pr` сначала на `origin`, потом
  локально; при `MERGE_MODE=local` только локально. Ветки нет – Runner
  останавливается с ошибкой до старта агента, причина называет ветку.
- В песочнице интеграционная ветка (`main` или `dev`) указывает на коммит базы.
  Агент и `/close` работают как сейчас.
- Pull request задачи: если база – ветка на `origin` и не интеграционная ветка,
  целевая ветка pull request – база (MR поверх MR). Иначе – интеграционная ветка.
  Ветка попытки `attempt/*` обычно локальная, ее pull request идет в интеграционную
  ветку.
- Список `commits` в `result.json` содержит только коммиты задачи, без коммитов
  базы.
- `--base` принимает только имя ветки. Тег, хеш коммита и значение, которое
  начинается с `-`, Runner отклоняет до вызова git.
- `result.json` пишет базу полем `base`: имя ветки. Без `--base` поле содержит
  имя интеграционной ветки.
- Зависимость `depends` закрыта, если база не содержит карточку этой задачи.
- Если в базе нет карточки задачи, Runner берет карточку из интеграционной ветки
  или из рабочей копии, как сейчас.
- Если ветка `feature/<slug>` владельца существует и не содержит базу, Runner
  останавливается с ошибкой до старта агента.
- При `MERGE_MODE=local` команда `next` сливает ветку задачи в интеграционную
  ветку, как сейчас. Коммиты базы приходят вместе с задачей.
- Без `--base` Runner работает как сейчас.

## Должно остаться

- Прогон без `--base` во всех режимах `BRANCH_MODEL` и `MERGE_MODE`.
- Ветки владельца, кроме ветки задачи, Runner не двигает. Ветку базы Runner не
  меняет и не пушит.
- Тесты `scripts/tests/test_runner.py` проходят. Новые случаи получают свои тесты.

Вне задачи: пакет в `/lead` и один MR (`lead-batch-one-mr`), сохранение попытки
(`runner-save-attempt`), режим «только приемка» (`runner-accept-only`), правка
`/lead`.

Готово, когда задача, запущенная с `--base` от ветки другой задачи, получает ее
изменения в начале работы, проверки «до» идут на этой ветке, а `result.json`
называет базу.

## Plan

### Context

`runner.py` берет коммит базы `self.base` из интеграционной ветки `self.target`.
Задача добавляет аргумент `--base <branch>`: база – любая ветка, интеграционная ветка
песочницы указывает на ее коммит.
Depends on: –

### What to implement

1. `main()`: разбор `<slug> [--base <branch>]`. Без значения у `--base` – справка и
   код 2.
2. Проверка имени базы в `main()`, до создания `Runner` и до первого вызова git:
   значение с `-` в начале, имя вне формата ветки, хеш коммита (7–40 hex),
   `refs/...` и ветка задачи `feature/<slug>`. Отказ – причина и справка в stderr,
   код 2, как для неверного slug.
3. `load_settings()`: `self.integration` – коммит интеграционной ветки (как сейчас
   `self.base`). Затем поиск базы: при `MERGE_MODE=pr` `ls-remote origin` с точным
   именем и `fetch` в `refs/remotes/origin/<base>`, иначе `refs/heads/<base>`; при
   `local` только `refs/heads/<base>`. Ветки нет – `RunError`, причина называет
   ветку. Тег с тем же именем дает причину «tag, not a branch».
   `self.base_name`, `self.base_ref`, `self.base`. `result["base"]` – имя из
   `--base` с `Runner.__init__`; без `--base` – имя интеграционной ветки после чтения
   настроек.
   Без `--base` или с `--base <интеграционная ветка>` – путь как сейчас.
4. `self.pr_target`: база, если она найдена на `origin` и не равна интеграционной
   ветке; иначе интеграционная ветка. База только локально при `pr` – заметка в
   `notes`: pull request идет в интеграционную ветку и несет коммиты базы.
5. `load_card()`: карточка из ветки владельца, иначе из базы, иначе из
   интеграционной ветки. Флаг `card_changed` (песочница коммитит карточку) и флаг
   `card_edited` (правка рабочей копии, ее восстанавливает `clean_up`) разделены.
   Отказ «not on origin» по `unpushed(card)` действует, только если карточку дает
   интеграционная ветка.
6. `unpushed()` сравнивает с `self.integration`, а не с базой. `is_open()` при базе,
   которая не интеграционная ветка, решает только по карточке зависимости в базе.
   Без `--base` – как сейчас.
7. `check_branch()`: если база не интеграционная ветка и ветка `feature/<slug>`
   владельца не содержит базу – `RunError` до старта агента.
8. `open_pull_request()`, `result["next"]`: целевая ветка `self.pr_target` (gh
   `--base`, gitlab `merge_request.target`, `finish-merge`).
9. Сообщения с именем интеграционной ветки про коммит базы (`default_image`,
   `load_settings`) называют базу.
10. Тесты в `scripts/tests/test_runner.py`: `start()` принимает аргументы; новые
    случаи ниже. Копия в `template/.claude/scripts/runner.py`. Раздел «Runner» в
    `template/WORKFLOW.md`, строка справки в docstring. Раздел называет правило
    шага 7 для ветки `feature/<slug>` и порядок слияния MR поверх MR: сначала база,
    потом задача; `next` указывает `finish-merge` с целевой веткой pull request.

### Files

Edit:

- `.claude/scripts/runner.py` – аргумент `--base`, база, цель pull request, поле
  `base`
- `template/.claude/scripts/runner.py` – копия
- `scripts/tests/test_runner.py` – новые тесты
- `template/WORKFLOW.md` – раздел «Runner»: `--base`, поле `base`

### Constraints

- Obvious bug or tech debt directly on the path: fix and document in "Changes along
  the way".
- Без `--base` поведение и `result.json` не меняются, кроме нового поля `base`.
- Runner не двигает и не пушит ветку базы и другие ветки владельца, кроме ветки
  задачи.
- Промпт агента `/go <slug> --runner` не меняется.
- `/lead` не меняется: это задача `lead-batch-one-mr`.

### Verification

- `python3 scripts/tests/test_runner.py` проходит.
- Новые тесты:
  - база на `origin` при `pr`: `RUNNER_CHECK='test -f base.txt'`, на `main` проверка
    «до» падает; pull request в базу; `commits` без коммитов базы; ветка базы не
    сдвинута ни локально, ни на `origin`;
  - база только локально при `pr`: pull request в `main`, заметка;
  - база при `local` и при `BRANCH_MODEL=dev`: `next` сливает задачу;
  - база без карточки задачи: карточка из `main`, коммит `docs: card`;
  - зависимость закрыта в базе, хотя локальный `main` правит ее карточку без push;
  - `--base main` равен прогону без аргумента; `base` в `result.json` без `--base`;
  - `hosting=gitlab`: `merge_request.target=<база>`;
  - отказы: значение с `-`, хеш, тег, нет ветки, ветка задачи как база, ветка задачи
    без базы.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py` пуст.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит.

### Changes along the way

- –
