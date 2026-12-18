---
title: "workflow.sh done находит Closes-Task в любом абзаце сообщения"
status: in-progress
priority: 1
created: 2026-12-18
---

# workflow.sh done находит Closes-Task в любом абзаце сообщения

Просьба владельца 2026-12-18: «Заводи и сразу её /lead» – на предложение «чтобы
`workflow.sh done` искал строку `Closes-Task:` в любом месте сообщения, а не только
среди трейлеров».

`workflow.sh done` читает `Closes-Task:` и `Milestone:` как трейлеры git. Git считает
трейлерами только последний абзац сообщения. Если после `Closes-Task:` идет отдельный
абзац, например `Co-Authored-By:`, задача пропадает из `done`. В `main` так потеряны
3 задачи из 12: `workflow-update` (`24a6081`), `runner-go-report` (`0279a52`),
`lead-session` (`4418953`).

## Что меняется

- `done` находит закрытую задачу по строке, которая начинается с `Closes-Task: `, в
  любом абзаце сообщения.
- Значение – slug карточки: `a-z0-9-`. Строка с другим значением, например
  `Closes-Task: <slug>`, задачу не дает.
- `Milestone:` читается так же, из того же коммита: строка начинается с
  `Milestone: `, значение – `a-z0-9-`. Коммит только с `Milestone:` задачу не дает.
- Строка с отступом, элемент списка или цитата (`  Closes-Task:`, `- Closes-Task:`,
  `> Closes-Task:`) задачу не дает.
- Упоминание `Closes-Task:` внутри строки текста задачу не дает: коммиты `c408463` и
  `e5cbf96` в `done` не попадают.

## Что остается

- Формат вывода: одна строка на коммит, `<hash> <дата> <slug> <milestone>`, порядок –
  новые сверху. Несколько `Closes-Task:` в одном коммите – через запятую, как сейчас.
- Коммиты, которые `done` находит сейчас, он находит и после правки.
- Копии `.claude/scripts/workflow.sh` и `template/.claude/scripts/workflow.sh`
  совпадают. Остальные команды `workflow.sh` не меняются.

## Вне задачи

- Тексты скиллов и правил о трейлерах (`/close`, `branching.md`, подсказка про squash
  в `runner.py`).
- Переписывание истории.

## Plan

### Context
`workflow.sh done` строит историю закрытых задач из коммитов. Сейчас он читает
`%(trailers:...)` git. Git видит трейлеры только в последнем абзаце, поэтому
`Co-Authored-By:` отдельным абзацем прячет `Closes-Task:`.
Depends on: –

### What to implement
1. `done_tasks` в `.claude/scripts/workflow.sh`: `git log --format` выдает на каждый
   коммит строку-заголовок с маркером `\036`, затем тело `%B`. `awk` собирает по
   коммиту строки `^Closes-Task: [a-z0-9-]+[ \t\r]*$` и `^Milestone: [a-z0-9-]+[ \t\r]*$`.
   Коммит без `Closes-Task:` не печатается. Вывод: `<hash> <дата> <slugs> <milestones>`,
   значения через запятую, разделители как сейчас (при пустом milestone строка
   кончается пробелом).
2. Тот же текст в `template/.claude/scripts/workflow.sh`. Комментарий в шапке про
   «trailers» поправить на «lines».
3. Тест `scripts/tests/workflow-done.sh`: временный репозиторий с копией
   `workflow.sh` в `$TMP/repo/.claude/scripts/` (`ROOT` берется из пути скрипта),
   коммиты на каждый случай карточки, сравнение вывода `done` с ожидаемым. Случаи:
   трейлер в последнем абзаце, `Closes-Task:` перед абзацем `Co-Authored-By:`, два
   `Closes-Task:` в коммите, коммит только с `Milestone:`, `Milestone:` с текстом после
   значения, `<slug>`, отступ, список, цитата, упоминание внутри строки, CRLF.
4. Тест добавить в `RUNNER_CHECK` в `.claude/workflow.conf`.

### Files
Create:
- scripts/tests/workflow-done.sh

Edit:
- .claude/scripts/workflow.sh – `done_tasks`, строка `done` в шапке
- template/.claude/scripts/workflow.sh – та же правка
- .claude/workflow.conf – новый тест в `RUNNER_CHECK`

### Constraints
- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Не менять другие команды `workflow.sh`, тексты скиллов и правил, историю git.
- Шапка `workflow.sh` сохраняет число строк: usage печатает `sed -n '2,23p'`.
- Только POSIX `awk` (macOS и Linux), без `gawk`-расширений.

### Verification
- `bash scripts/tests/workflow-done.sh` проходит.
- До `/close`: `.claude/scripts/workflow.sh done` в этом репозитории печатает 12 задач, среди них
  `workflow-update`, `runner-go-report`, `lead-session`; нет `c408463`, `e5cbf96`.
- Вывод `done` до правки сохранен в `/tmp/done-before.txt`;
  `grep -Fxvf <(workflow.sh done) /tmp/done-before.txt` пуст.
- `diff .claude/scripts/workflow.sh template/.claude/scripts/workflow.sh` пуст.
- `bash -n` и `shellcheck` (если есть) на измененных скриптах.
- `RUNNER_CHECK` проходит.

### Changes along the way
- /check-plan: путь копии скрипта в тесте, список случаев теста, число строк шапки,
  способ сравнить вывод до и после – уточнения плана.
- /code-review: `done` принимает `Closes-Task:` и `Milestone:` без пробела или с
  несколькими пробелами после двоеточия. Старый разбор трейлеров git принимал эти
  строки, и такие коммиты должны остаться в `done`.
