---
title: "Ветки attempt/* не копятся в репозитории владельца"
status: in-progress
priority: 5
created: 2026-12-20
milestone: factory-remote
---

# Ветки attempt/* не копятся в репозитории владельца

Runner сохраняет работу неудачного прогона в локальную ветку `attempt/<slug>-<n>`.
Никто эти ветки не удаляет, и они захламляют репозиторий владельца. Задача: удалять
ветки попыток задачи, когда задача закрыта.

## Решения владельца

- 2026-12-20: при закрытии задачи удаляются все ее ветки `attempt/<slug>-<n>`:
  `workflow.sh finish-merge` в `MERGE_MODE=pr` и `/close` в `MERGE_MODE=local`. Пока
  задача открыта, попытки остаются.
- 2026-12-20: вариант «скрытая ссылка `refs/attempts/<slug>/<n>` вместо ветки»
  отклонен. Мусор все равно копится, только скрытый, а `--base` усложняется.

## Решения лидера (владелец подтверждает при запуске)

- `finish-merge` узнает slug задачи по трейлеру `Closes-Task: <slug>` в коммитах
  ветки задачи. Если трейлера нет, slug – часть имени ветки после последнего `/`
  (`feature/<slug>`, `hotfix/<slug>`). Ветка с именем по правилам чужого проекта
  (`fix/123-crash`) тоже работает: ее коммит закрытия несет трейлер.
- Удаляются только ветки вида `attempt/<slug>-<число>`. Ветки попыток другой задачи
  остаются, также задачи, чей slug начинается с этого slug: при slug `foo` ветка
  `attempt/foo-bar-1` остается.
- `finish-merge` удаляет попытки только после успешного завершения. Если команда
  отказывает (ветка не `MERGED`, незакоммиченные изменения), ни одна ветка попытки
  не удаляется.
- Вывод `finish-merge` называет удаленные ветки попыток.

## Что меняется

- `.claude/scripts/workflow.sh` и `template/.claude/scripts/workflow.sh`, команда
  `finish-merge`. Обе копии остаются одинаковыми.
- `.claude/skills/close/SKILL.md` и `template/.claude/skills/close/SKILL.md`: шаг
  `MERGE_MODE=local` удаляет ветки попыток задачи после слияния; шаг 7 говорит, что
  `finish-merge` их удаляет. Обе копии остаются одинаковыми.
- `template/WORKFLOW.md`, раздел «Attempt»: когда ветки попыток удаляются.
- Тест проекта на новое поведение `finish-merge` в `scripts/tests/`, в наборе
  `RUNNER_CHECK`.

## Что остается

- Все прежнее поведение `finish-merge`: проверка слияния, обновление цели, удаление
  ветки задачи, отказы и их тексты, коды выхода. Вызов
  `workflow.sh finish-merge <branch> <target>` не меняется.
- Runner создает ветки попыток как раньше, нумерация не меняется.
- Остальные команды `workflow.sh` не меняются.

## Вне задачи

- Удаленные (remote) ветки попыток: runner их не пушит.
- Уборка уже накопленных веток попыток в существующих проектах.
- Удаление попыток отклоненной задачи (`status: rejected`).

## Plan

### Context

Runner сохраняет работу неудачного прогона в ветку `attempt/<slug>-<n>`
(`.claude/scripts/runner.py`, `save_attempt`). Runner работает только с
`PROFILE=project`, поэтому ветки попыток лежат в репозитории кода. Задача добавляет
удаление этих веток при закрытии задачи.
Depends on: –

### What to implement

1. `finish_merge` в `workflow.sh` находит slug задачи и список веток попыток до
   обновления цели и до удаления ветки задачи. Источник slug – строки
   `Closes-Task: <slug>` в коммитах `<branch>`, которых нет в локальной цели
   (`refs/heads/<target>`). Если локальная цель уже содержит `<branch>` (владелец
   сделал `git pull`), источник – ближайший к вершине `<branch>` коммит со строкой
   `Closes-Task:`. Разбор строки такой же, как в `done_tasks`: значение `a-z0-9-`,
   пробелы и CR вокруг допустимы. Если строк нет, slug – часть имени ветки после
   последнего `/`.
2. Сразу после удаления ветки задачи `finish_merge` удаляет `git branch -D` локальные
   ветки `attempt/<slug>-<число>` каждого найденного slug. Отбор – `for-each-ref
   refs/heads/attempt/` и точное совпадение имени. Отказ git для одной ветки (ветка
   открыта в worktree) не прерывает команду: код выхода 0, ветка названа в выводе как
   неудаленная.
   Первая строка вывода прежняя. Вторая строка появляется, только если ветки попыток
   есть: `Attempt branches deleted: <список>.` и, при отказе,
   `Attempt branches kept: <список>.`
3. Отказы `finish_merge` (не `MERGED`, незакоммиченные изменения, нет ответа remote)
   остаются до любого удаления.
4. `/close`, шаг 5 `MERGE_MODE=local`: после `branch -d` удалить ветки
   `attempt/<slug>-<число>` командой `git branch -D` в блоке кода. Ветка попытки
   не слита в цель, поэтому `-d` ее не удаляет. Шаг 6: строка отчета об
   удаленных попытках. Шаг 7: `finish-merge` удаляет и ветки попыток.
5. `template/WORKFLOW.md`, раздел «Attempt»: ветки попыток живут, пока задача открыта;
   `/close` и `finish-merge` удаляют их. Комментарий к `finish-merge` в списке
   команд называет попытки.
6. Тест `scripts/tests/workflow-finish-merge.sh` с bare-remote; добавить его в
   `RUNNER_CHECK` в `.claude/workflow.conf`.
7. Скопировать `workflow.sh` и `close/SKILL.md` в `template/`; копии одинаковые.

### Files

Create:
- `scripts/tests/workflow-finish-merge.sh`

Edit:
- `.claude/scripts/workflow.sh`, `template/.claude/scripts/workflow.sh` – `finish_merge`
- `.claude/skills/close/SKILL.md`, `template/.claude/skills/close/SKILL.md` – шаги 5–7
- `template/WORKFLOW.md` – раздел «Attempt», комментарий к `finish-merge`
- `.claude/workflow.conf` – `RUNNER_CHECK`

### Constraints

- Вызов `finish-merge <branch> <target>`, тексты отказов и коды выхода не меняются.
- Первая строка успешного вывода `finish-merge` не меняется: `next` runner и
  `/close` опираются на нее.
- Удаляются только ветки, имя которых точно равно `attempt/<slug>-<число>`.
- Остальные команды `workflow.sh` и runner не меняются.

### Verification

- `bash scripts/tests/workflow-finish-merge.sh` проходит. Тест проверяет: трейлер в
  ветке с чужим именем (`fix/123-crash`), запасной slug из имени ветки, rebase-слияние,
  сохранение `attempt/<slug>-bar-1`, `attempt/<slug>-x`, попыток другой задачи,
  отказ при `OPEN` и при незакоммиченных изменениях без удаления попыток, локальную
  цель с уже влитой веткой, попытку в worktree (код 0, ветка в `kept`). Тест
  сравнивает первую строку вывода точно и проверяет одну строку вывода без попыток.
- `diff .claude/scripts/workflow.sh template/.claude/scripts/workflow.sh` пуст.
- `diff .claude/skills/close/SKILL.md template/.claude/skills/close/SKILL.md` пуст.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит целиком.
- `shellcheck` для `workflow.sh` и нового теста без новых замечаний, если shellcheck
  установлен.

### Changes along the way

- Решение лидера про `fix/123-crash` верно для `PROFILE=project`: ветка из поля
  `branch:` карточки несет трейлер коммита закрытия. В devmeta-профилях коммиты кода
  трейлеров не несут, но runner там не работает и попыток нет.
- `/check-plan`: slug ищется и при локальной цели, которая уже содержит ветку задачи
  (ближайший трейлер от вершины ветки).
