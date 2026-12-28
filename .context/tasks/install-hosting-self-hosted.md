---
title: "Установка задает HOSTING для своего домена GitLab"
status: rejected
priority: 40
created: 2026-12-19
milestone: template-base
---

# Установка задает HOSTING для своего домена GitLab

`workflow.sh hosting` узнает хостинг по адресу `origin`. Свой сервер GitLab с
нейтральным доменом (рабочий проект) он не узнает, и `HOSTING` в
`.claude/workflow.conf` владелец задал вручную при переезде 2026-12-18.

Нужно: при установке и при `--take-over` агент проверяет `workflow.sh hosting`.
Если ответ `other`, агент спрашивает владельца и записывает `HOSTING`. Правило идет
в `INSTALL.md`.

Связано: `hosting-setup-reference`.

Готово, когда установка в репозиторий с `origin` на нейтральном домене задает
вопрос о хостинге и записывает `HOSTING`.

## Находки

1. 2026-12-21, mcp-gateway: агент решил, что `/close` при `MERGE_MODE=pr` работает
   только через `gh`, и предложил заменить `/close` шаблона своим. `/close` шаблона
   открывает merge request через push options, если `workflow.sh hosting` отвечает
   `gitlab`. Нужно: вопрос `WT_MERGE_MODE` в `INSTALL.md` говорит, что `pr`
   работает с GitHub и GitLab, а для своего домена задает `HOSTING`.
   → install-hosting-self-hosted

## Reason

2026-12-28, `/roadmap`: merged into `hosting-setup-reference` – обе карточки
настраивают хостинг при установке, один PR в `INSTALL.md` и `SETUP.md`.
