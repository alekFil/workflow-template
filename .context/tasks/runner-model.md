---
title: "Ключ RUNNER_MODEL: агент runner на более дешевой модели"
status: rejected
priority: 15
created: 2026-12-21
milestone: factory-remote
---

# Ключ RUNNER_MODEL: агент runner на более дешевой модели

Идея из пилота лидеров (`leader-fresh-context`, «Из пилота лидеров», п. 6): ключ
`RUNNER_MODEL` запускает `/go` в runner на более дешевой модели, например Sonnet.

## Reason

Решение владельца 2026-12-21: снижение модели агентов не предлагать. Расход
снижаем через контекст лидера, а не через качество кода.
