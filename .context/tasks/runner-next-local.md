---
title: "Runner: команда next для local повторяет /close не полностью"
status: next
priority: 6
created: 2027-01-01
---

# Runner: команда next для local повторяет /close не полностью

Аудит 2027-01-01, находка 22 (`instructions-audit-rest`). С `MERGE_MODE=local`
runner печатает в `next` команду `git switch <target> && git merge --ff-only
<branch> && git branch -d <branch>`. `/close` шаги 4–5 делают больше: rebase на
цель и удаление веток попыток `attempt/<slug>-<n>`. `/lead` шаг 10 выполняет
команду из `next`, поэтому ветки попыток остаются, а слияние падает, если цель
ушла вперед. Правка – в `runner.py`, там живет причина; `WORKFLOW.md` «Runner»
описывает `next`.

## Simplicity

1. **Case** – аудит 2027-01-01: два способа локального слияния расходятся.
2. **Minimum** – `next` для `local` делает то же, что `/close` шаги 4–5, или
   называет эти шаги вместо своей команды.
3. **Cost** – строка в `runner.py`, тест в `scripts/tests/test_runner.py`, строка
   в `WORKFLOW.md`.
4. **Cheaper** – текст в `/lead` в обход `next` – второй способ, отклонен.
5. **Known limit** – `MERGE_MODE=pr` не затронут.
6. **Cause** – `runner.py` собирает `next` для `local` сам, без шагов `/close`.
