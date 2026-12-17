---
title: "Отчет /go под Runner не противоречит итогу Runner"
status: in-progress
priority: 3
created: 2026-12-17
milestone: factory-project
---

# Отчет /go под Runner не противоречит итогу Runner

Просьба владельца: `/lead runner-go-report` – выполнить эту карточку.

На задаче `runtime-setup-uv-hint` 2026-12-17 агент под Runner написал в отчете
«Pull request не создан». Runner в это время отправил ветку и открыл pull request #10.
В песочнице `origin` – локальный bare-репозиторий, хостинг определяется как `other`.
Агент также запустил `watch-merge` внутри песочницы, и этот шаг не дал пользы.

## Что нужно

- Runner запускает агента командой `/go <slug> --runner`: аргумент `--runner` говорит
  `/go`, что задачу выполняет Runner.
- `/go` с `--runner` в шаге закрытия делает все шаги `/close` до отправки ветки
  включительно. В `MERGE_MODE=pr` ветка по-прежнему уходит в `origin` песочницы:
  оттуда Runner ее забирает.
- `/go` с `--runner` не открывает pull request, не дает ссылку на его создание, не
  запускает `watch-merge` и не выполняет второй проход `/close`.
- Отчет `/go` с `--runner` не пишет, создан ли pull request и слита ли ветка. Он
  пишет, что ветку доставляет Runner.
- Новое поведение Runner покрыто тестом в `scripts/tests/test_runner.py`.

## Что не меняется

- `/go` без `--runner` и `/close` работают как раньше.
- В Runner не меняются отправка ветки, pull request и доставка результата.
- Копии `runner.py`, скиллов `go` и `close` в двух слоях совпадают.
- Текст скиллов на английском, строки не длиннее 88 символов, без длинного тире.

## Вне задачи

Логика отправки и pull request в Runner, другие скиллы, установщик.

## Plan

### Context
Runner (`.claude/scripts/runner.py`) запускает `/go` в песочнице и сам доставляет
ветку: отправка, pull request, `next`. Агент об этом не знает и пишет в отчете о
pull request то, что не совпадает с итогом Runner.
Depends on: –

### What to implement
1. `runner.py`: агент получает промпт `/go <slug> --runner`; строка лога и docstring
   называют ту же команду.
2. Скилл `go`: аргумент `--runner` в `argument-hint` и в разделе `## Arguments`.
3. Скилл `go`, шаг 8: с `--runner` выполнить шаги 1–5 `/close`; в `MERGE_MODE=pr`
   шаг 5 заканчивается `git push` в `origin` песочницы, как его пишет шаг 5. Не открывать pull request, не
   давать ссылку на создание, не запускать `watch-merge`, не делать второй проход.
4. Скилл `go`, раздел `## Report`: с `--runner` отчет пишет «ветку доставляет
   Runner» и не пишет о pull request и слиянии.
5. Тест в `scripts/tests/test_runner.py`: фейковый `claude` получает
   `-p "/go add-greeting --runner"`.
6. Скопировать `runner.py` и скилл `go` в `template/`.

### Files
Edit:
- `.claude/scripts/runner.py` – промпт, лог, docstring
- `template/.claude/scripts/runner.py` – копия
- `.claude/skills/go/SKILL.md` – аргумент `--runner`, шаг 8, отчет
- `template/.claude/skills/go/SKILL.md` – копия
- `scripts/tests/test_runner.py` – тест команды агента

### Constraints
- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Скилл `close` не меняется: все правило `--runner` живет в `go`.
- В Runner не меняются отправка ветки, pull request и доставка.
- Строки скиллов не длиннее 88 символов, без длинного тире.

### Verification
- `python3 scripts/tests/test_runner.py` проходит; новый тест падает на старом промпте.
- `bash scripts/tests/install-docs.sh` проходит.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py`,
  `diff -r .claude/skills/go template/.claude/skills/go` и
  `diff -r .claude/skills/close template/.claude/skills/close` пусты.
- `git diff --quiet main -- .claude/skills/close template/.claude/skills/close`
  дает код 0.
- `grep -c -- '--runner' .claude/skills/go/SKILL.md` дает не меньше 3.
- `awk 'NR > 6 && length > 88' .claude/skills/go/SKILL.md` пуст; `grep -cP '\x{2014}'` по
  измененным файлам дает 0.

### Changes along the way
- `.context/blueprint.md:90` называет команду `claude -p "/go <slug>"`. Blueprint
  правит владелец: правка уходит в отчет как предложение для `/sync`.
