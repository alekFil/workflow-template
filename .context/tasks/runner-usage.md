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

## Что сделать

- Runner: `result.json` пишет токены прогона: ввод, запись в кэш, чтение из кэша,
  вывод. Поля заполнены и при `timeout`, ошибке и `check-failed`.

Из `leader-fresh-context`: п. 4 (токены в `result.json`).

Готово, когда `result.json` любого прогона агента, также прогона с `timeout`,
ошибкой и `check-failed`, содержит 4 числа токенов.
