---
title: "Runner: статус incomplete при пропущенном шаге"
status: in-progress
priority: 11
created: 2026-12-22
milestone: factory-remote
---

# Runner: статус incomplete при пропущенном шаге

Пункт 3 карточки `no-skip-for-time`. В iTeach 2026-12-19 агент задачи
`index-fast-build` пропустил `/polish` и `/code-review`, чтобы сберечь время. Runner
отметил прогон `finished`, и лидер попросил слияния без ревью. Решение владельца
2026-12-19: шаг цепочки не пропускается ради времени.

Решения владельца 2026-12-22: эта часть `no-skip-for-time` идет через runner
отдельной задачей пакета. Текстовые пункты `no-skip-for-time` лидер правит вручную.

## Что должно измениться

- Runner считает шаг выполненным, если в `run.jsonl` прогона есть вызов
  инструмента `Skill`, у которого поле `skill` входа равно `polish` или
  `code-review`. Нужны оба вызова.
- Если вызова хотя бы одного шага нет, а проверки после прогона прошли, статус
  результата `incomplete`. `reason` называет пропущенные шаги.
- При `incomplete` runner не доставляет ветку и не открывает pull request. Работа
  агента сохраняется в `attempt/<slug>-<n>`, как при другом неуспешном прогоне.
  Код выхода runner не 0.
- Если проверки после прогона упали, статус `check-failed`, как сейчас.
- `--accept-only` (и с `--base attempt/...`) агента не запускает и шаги не проверяет.
  Лидер сам доделывает пропущенный шаг и доставляет попытку через
  `--accept-only --base attempt/<slug>-<n>`. Это работает и для попытки, в которой
  агент уже закрыл карточку.
- Шаг засчитывается только при точном имени: `template:polish`, `polish-lite`,
  `code-review:code-review` не засчитываются. Вход вызова может содержать `args`.
- `/go` обоих слоев, шаги 5 и 6: агент вызывает `/polish` и `/code-review`
  инструментом `Skill`, чтобы runner видел вызов.
- docstring `runner.py` и `template/WORKFLOW.md`, раздел «Runner», описывают статус
  `incomplete` и признак шага.
- Тесты проекта с поддельным агентом пишут вызовы шагов в лог там, где прогон должен
  кончиться `finished`. Новые тесты проверяют `incomplete`.

## Что должно остаться

- Прогон с обоими вызовами и прошедшими проверками доставляет ветку и кончается
  `finished`.
- Другие статусы (`timeout`, `limit`, `check-failed`, `accept-broken`,
  `accept-unreviewed`) работают как раньше.
- `runner.py` и `workflow.sh` одинаковы в корне и в `template/`.
- Проверка проекта `RUNNER_CHECK` проходит.

## Вне задачи

- Текст отчета `/go` (раздел «Не запускал», первая строка отчета) и правила `/lead`:
  их лидер правит вручную.
- Статус pipeline в `workflow.sh merge-state`: карточка `merge-state-pipeline`.

## Оценка

1 часть, runner около 45 минут, слияние 1 (pull request пакета).

## Plan

### Context

Runner (`.claude/scripts/runner.py`) отмечает прогон `finished` без признака шагов
`/polish` и `/code-review`. Задача добавляет статус `incomplete`: проверки прошли,
но в `run.jsonl` нет вызова шага.
Depends on: –

### What to implement

1. `read_event` читает события `assistant`: блок `tool_use` с `name` `Skill` и
   `input.skill` из `STEPS = ("polish", "code-review")` добавляет шаг в
   `self.steps`. Сравнение имени точное.
2. `execute` в режиме агента после `accept_result()` вызывает `check_steps()`.
   Нет шага – `RunError(..., "incomplete")`, `reason` называет пропущенные шаги.
   `deliver()` не идет; `save_attempt()` сохраняет попытку, как при `check-failed`.
3. `--accept-only --base attempt/<slug>-<n>` принимает попытку без карточки
   (агент закрыл задачу): runner не делает закрывающий коммит и доставляет
   коммит попытки как есть: `update-ref INSPECTED <attempt_tip>` в репозитории
   inspection вместо `close_attempt()`, иначе `deliver()` не найдет ref. Заголовок карточки берется из коммита перед
   удалением, как в `load_done_card`. Нет карточки во всей истории попытки –
   `error`, как сейчас.
4. Docstring `runner.py`, `template/WORKFLOW.md` («Runner», таблица статусов,
   «Attempt», «Deliver the attempt»): статус `incomplete`, признак шага, закрытая
   попытка. «Acceptance only»: песочница остается и после `incomplete`.
   «Deliver the attempt»: строка «an attempt without the card ... `error`»
   меняется; runner доставляет попытку только в сохраненном виде, поэтому
   правки лидера после шага идут в pull request после доставки.
5. `/go` обоих слоев, шаги 5 и 6: вызов `/polish` и `/code-review` инструментом
   `Skill`.
6. Тесты: поддельный `claude` пишет вызовы `Skill` по `FAKE_STEPS` (по умолчанию
   оба шага). Новые тесты: `incomplete` без одного шага, без обоих, с неточным
   именем, с `args`; попытка сохранена; доставка закрытой попытки через
   `--accept-only --base`; `--accept-only` из песочницы после `incomplete`.
7. Копия `runner.py` в `template/` равна корневой.

### Files

Edit:

- `.claude/scripts/runner.py`, `template/.claude/scripts/runner.py` – шаги,
  статус, закрытая попытка, docstring
- `scripts/tests/test_runner.py` – `FAKE_STEPS`, новые тесты, тест
  `test_deliver_a_closed_attempt_is_refused` меняется на доставку
- `.claude/skills/go/SKILL.md`, `template/.claude/skills/go/SKILL.md` – шаги 5, 6
- `template/WORKFLOW.md` – раздел «Runner»
- `.claude/skills/retro/SKILL.md`, `template/.claude/skills/retro/SKILL.md` –
  статус `incomplete` в списке статусов прогонов

### Constraints

- `--accept-only` (с `--base` и без) шаги не проверяет.
- Другие статусы не меняются; `check-failed` идет раньше `incomplete`.
- Текст отчета `/go` и правила `/lead` не меняются (вне задачи).

### Verification

- `python3 scripts/tests/test_runner.py` проходит.
- `cmp .claude/scripts/runner.py template/.claude/scripts/runner.py`,
  `cmp .claude/scripts/workflow.sh template/.claude/scripts/workflow.sh`.
- `diff .claude/skills/go/SKILL.md template/.claude/skills/go/SKILL.md` и то же
  для `retro` пусты; `grep -n Skill .claude/skills/go/SKILL.md` показывает шаги
  5 и 6.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит.

### Changes along the way

- `/check-plan`: `INSPECTED` для закрытой попытки, `/retro` в списке файлов,
  разделы «Acceptance only» и «Deliver the attempt», проверка двух слоев `/go`.
- `/polish`: общий метод `card_versions` для `load_done_card` и
  `load_attempt_card`; ветка закрытой попытки в `execute`, а не в `close_attempt`.
- `/code-review`: закрытая попытка доставляется, только если коммит удаления
  карточки несет `Closes-Task: <slug>`. Иначе `error`. Тест
  `test_deliver_an_attempt_that_deletes_the_card`.
- `/code-review`: `template/WORKFLOW.md` говорит «сначала доставь, потом сделай
  шаг на ветке задачи». Runner доставляет только сохраненную попытку.
- Проверка `/retro` получила статус `incomplete`.

## ADR candidates

- Признак шага – точное имя навыка в вызове `Skill` из `run.jsonl`. Лидер может
  доставить `incomplete` через `--accept-only` до выполнения шага: проверка
  runner сигнализирует о пропуске, но не запрещает доставку.
