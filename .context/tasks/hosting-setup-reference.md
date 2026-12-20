---
title: "SETUP.md: настройка веток на GitHub и GitLab"
status: next
priority: 34
created: 2026-11-28
milestone: template-base
---

# SETUP.md: настройка веток на GitHub и GitLab

Шаблон не настраивает хостинг, но режимы слияния зависят от его настроек. Нужна
справка в `SETUP.md`: какие настройки GitHub и GitLab совместимы с `BRANCH_MODEL` и
`MERGE_MODE`. Отдельно: защищенный `main` несовместим с `trunk` и `local`, правило об
этом идет в `.claude/rules/branching.md` обоих слоев.

Подробности – таблица настроек, ограничения GitHub Free, защищенный `main`:
`.context/discussions/2026-12-18-roadmap.md`, раздел «hosting-setup-reference».

Связано: `pr-tool`.

## Из пилота лидеров (`pilot-open-findings`, 2026-12-20)

Текст находок перенесен без изменений, номера исходные.

9. Новый проект в GitLab: напомнить владельцу о fast-forward merge и удалении
   ветки до первого MR.
