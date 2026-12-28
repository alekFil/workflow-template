---
title: "Хостинг при установке: HOSTING и настройка веток в SETUP.md"
status: next
priority: 44
created: 2026-11-28
milestone: template-base
---

# Хостинг при установке: HOSTING и настройка веток в SETUP.md

Шаблон не настраивает хостинг, но режимы слияния зависят от его настроек. Нужна
справка в `SETUP.md`: какие настройки GitHub и GitLab совместимы с `BRANCH_MODEL` и
`MERGE_MODE`. Отдельно: защищенный `main` несовместим с `trunk` и `local`, правило об
этом идет в `.claude/rules/branching.md` обоих слоев.

Подробности – таблица настроек, ограничения GitHub Free, защищенный `main`:
`.context/discussions/2026-12-18-roadmap.md`, раздел «hosting-setup-reference».

## HOSTING для своего домена GitLab (из `install-hosting-self-hosted`)

`workflow.sh hosting` узнает хостинг по адресу `origin`. Свой сервер GitLab с
нейтральным доменом (рабочий проект) он не узнает, и `HOSTING` в
`.claude/workflow.conf` владелец задал вручную при переезде 2026-12-18.

Нужно: при установке и при `--take-over` агент проверяет `workflow.sh hosting`.
Если ответ `other`, агент спрашивает владельца и записывает `HOSTING`. Правило идет
в `INSTALL.md`. Вопрос `WT_MERGE_MODE` в `INSTALL.md` говорит, что `pr` работает с
GitHub и GitLab, а для своего домена задает `HOSTING`. Случай 2026-12-21,
mcp-gateway: агент решил, что `/close` при `MERGE_MODE=pr` работает только через
`gh`, и предложил заменить `/close` шаблона своим.

Готово, когда установка в репозиторий с `origin` на нейтральном домене задает
вопрос о хостинге и записывает `HOSTING`.

Связано: `pr-tool`.

## Из пилота лидеров (`pilot-open-findings`, 2026-12-20)

Текст находок перенесен без изменений, номера исходные.

9. Новый проект в GitLab: напомнить владельцу о fast-forward merge и удалении
   ветки до первого MR.
