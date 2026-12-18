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

Состав команды определяет пилот `leader-pilot`. Если пилот покажет, что хватает
раздела в `WORKFLOW.md`, карточка отклоняется.
