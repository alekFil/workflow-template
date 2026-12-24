---
title: "Runner: токены прогона в result.json"
status: next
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
