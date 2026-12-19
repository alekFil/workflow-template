---
title: "Запуск лидера проекта одной командой"
status: next
priority: 2
created: 2026-12-18
milestone: factory-remote
depends: leader-pilot
---

# Запуск лидера проекта одной командой

Одна команда запускает лидера проекта или находит уже запущенного: сессия `tmux` по
имени проекта, Claude Code с Remote Control. Например `workflow.sh leader`.

Пилот `leader-pilot` показал: запуск вручную – 4 шага (`tmux new`, `claude`,
`/rename` и `/remote-control`), раздел «Leader on a server» в `WORKFLOW.md`. Команда
собирает их в один шаг и находит уже запущенного лидера.
