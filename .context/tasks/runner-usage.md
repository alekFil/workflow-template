---
title: "Runner: токены прогона в result.json"
status: in-progress
priority: 14
created: 2026-12-21
milestone: factory-remote
---

# Runner: токены прогона в result.json

Замеры расхода 2026-12-19 и 2026-12-21 сделаны вручную по транскриптам лидеров и
`run.jsonl` прогонов. В `result.json` есть только `cost_usd`, и у прогона с
`timeout` или ошибкой это поле пустое.

Решение владельца 2026-12-23: задача делится на 2 карточки. Эта карточка – токены в
`result.json`. Счетчик за период и `/retro` – карточка `usage-report`.

## Что известно о логе `claude`

Разбор `run.jsonl` прогона `update-settings-hook` 2026-12-23:

- Итоговое событие `type: result` содержит `modelUsage`: по каждой модели
  `inputTokens`, `cacheCreationInputTokens`, `cacheReadInputTokens`,
  `outputTokens`. Сумма по моделям включает субагентов и сходится с
  `total_cost_usd`.
- Поле `usage` итогового события меньше: в нем только часть сессии. Для итога оно
  не подходит.
- События `type: assistant` несут `message.usage`. Одно сообщение приходит
  несколькими событиями с одним `message.id`: 217 событий, 111 сообщений. Сообщения
  субагентов идут с `parent_tool_use_id`. `output_tokens` в этих событиях меньше
  итога: событие показывает начало ответа.

## Что должно измениться

- `result.json` и вывод Runner получают поле `tokens`:

  ```json
  {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "source": "result"}
  ```

  `input` – `inputTokens`, `cache_write` – `cacheCreationInputTokens`,
  `cache_read` – `cacheReadInputTokens`, `output` – `outputTokens`.
- Если агент дал итоговое событие с `modelUsage`, числа – сумма `modelUsage` по
  всем моделям, `source: "result"`. Так при `finished`, `check-failed` и `stopped`
  с итоговым событием.
- Если итогового события нет (`timeout`, агент вышел без него), числа – сумма
  `message.usage` событий `assistant` лога, каждое сообщение (`message.id`) один
  раз, субагенты тоже; `source: "log"`. `output` здесь меньше настоящего, поэтому
  поле `source` говорит, откуда числа.
- Прогон, который остановился до агента (`accept-unreviewed`, `accept-broken`,
  проверки «до»), и прогон `--accept-only` пишут `tokens: null`. Поле есть всегда.

## Что остается

- `cost_usd`, `rate_limit` и другие поля результата остаются как есть.
- Статусы прогона не меняются.

## Вне задачи

- Счетчик за период, лидер и `/retro` – карточка `usage-report`.
- Итоговое событие без `modelUsage` (старый `claude`): исполнитель решает сам,
  считать ли тогда по логу; решение идет в отчет.

## Решения

Решения лидера 2026-12-24, по рекомендации; владелец подтверждает их «да» на прогон:

- итог берем из `modelUsage`, а не из `usage`: только он включает субагентов и
  сходится с ценой;
- без итогового события считаем по логу и помечаем `source: "log"`;
- имена полей: `input`, `cache_write`, `cache_read`, `output`, `source`.

## Оценка

1 часть, Runner около 30 мин, 1 слияние у владельца.

Из `leader-fresh-context`: п. 4 (токены в `result.json`).

## Plan

### Context

Runner (`.claude/scripts/runner.py`) запускает агента и пишет события в `run.jsonl`.
Поле `tokens` дает расход прогона без ручного разбора лога. Его читает карточка
`usage-report`.

Depends on: –

Data volume: один `run.jsonl` за прогон, несколько сотен событий `assistant`. Runner
читает файл один раз, построчно, после остановки агента.

Проверка 17 логов прогонов на этой машине: `modelUsage` в повторных событиях `result`
одинаков или накоплен, поэтому события `result` не складываются. Повторные события
одного `message.id` несут одинаковый `usage`.

### What to implement

1. Функция `count_tokens(path)` в `runner.py`. Она читает лог и возвращает `tokens`.
   Последнее событие `result` с непустым `modelUsage` дает сумму по моделям и
   `source: "result"`. Без такого события функция складывает `message.usage` событий
   `assistant`, каждый `message.id` один раз, и пишет `source: "log"`.
2. Строка не JSON, оборванная строка, событие другой формы и нечисловое значение не
   ломают подсчет: они дают 0. Функция читает лог как байты: в нем есть и stderr.
   Лог без событий `system`, `assistant` и `result` дает `None`: агент не начал работу.
3. Поле `tokens` в `Runner.result` после `cost_usd`, начальное значение `None`. `main`
   заполняет его перед `runner.save()`, если лог агента есть. Так поле получают все
   исходы: `finished`, `timeout`, остановка сигналом, ошибка. Ошибка подсчета идет в
   `notes`, статус прогона не меняется.
4. Описание поля в docstring `runner.py` и в `template/WORKFLOW.md`.
5. Копия `runner.py` в `template/` совпадает с корневой.
6. Тесты в `scripts/tests/test_runner.py`. Поддельный `claude` получает 2 настройки:
   события лога и список `modelUsage`, по одному на каждое событие `result`. Новый
   режим `no-result` завершает агента без итога. Суммы лога, первого и последнего
   `result` в тестах разные.

### Files

Edit:

- `.claude/scripts/runner.py` – функция, поле, вызов, docstring
- `template/.claude/scripts/runner.py` – та же правка
- `template/WORKFLOW.md` – поле `tokens` в описании результата
- `scripts/tests/test_runner.py` – настройки поддельного `claude` и тесты

### Constraints

- `cost_usd`, `rate_limit`, другие поля и статусы не меняются.
- Счетчик за период и `/retro` не трогать: карточка `usage-report`.
- `.context/blueprint.md` не менять без согласия владельца.

### Verification

- `python3 scripts/tests/test_runner.py` проходит. Тесты проверяют точные числа:
  - `finished` с 2 моделями и повторным `result`: сумма последнего `modelUsage`,
    `source: "result"`; `check-failed` и `stopped` – тоже `result`;
  - `timeout`, выход агента без итога и остановка сигналом: сумма по логу,
    повторный `message.id` один раз, субагент учтен, `source: "log"`;
  - `result` без `modelUsage`: сумма по логу;
  - `accept-unreviewed`, `accept-broken` и `--accept-only`: поле есть, значение `null`;
  - события неверной формы не меняют статус прогона, верные числа рядом учтены;
  - лог без событий агента: `null`;
  - лог не читается: статус прежний, `tokens: null`, строка в `notes`, `result.json`
    записан.
- `cmp .claude/scripts/runner.py template/.claude/scripts/runner.py` – без различий.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит.

### Changes along the way

- `result` без `modelUsage` или с пустым `modelUsage`: Runner считает по логу,
  `source: "log"`. Карточка оставила выбор исполнителю.
- Лог без событий агента дает `tokens: null`: контейнер или процесс не начал работу.
- Разбор строки лога вынесен в `parse_event`: его вызывают `read_event` и
  `count_tokens`.
- Если агент дал итог, продолжил работу и остановился без нового итога, числа берутся
  из последнего итога. Так задает карточка; `template/WORKFLOW.md` называет эту границу.
