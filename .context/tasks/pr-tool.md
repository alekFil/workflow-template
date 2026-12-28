---
title: "/close: merge request из форка на GitLab"
status: rejected
priority: 43
created: 2026-11-28
milestone: template-base
---

# /close: merge request из форка на GitLab

`/close` открывает pull request на GitHub через `gh` или по ссылке, а на GitLab – через
push options. Хостинг определяет `workflow.sh hosting`: по адресу `origin` или по ключу
`HOSTING`. Отдельного ключа `PR_TOOL` нет, `glab` не используется.

Остался профиль `contribution` на GitLab. Сейчас `/close` отправляет ветку в форк и дает
ссылку. Проверить, открывает ли push в форк merge request в upstream с опцией
`merge_request.target_project`. Если да, добавить этот способ в скилл `close` обоих
слоев.

## Reason

2026-12-28, `/roadmap`, оценка усложнения: вклада в чужой проект на GitLab нет.
