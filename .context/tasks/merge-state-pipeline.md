---
title: "Статус pipeline в workflow.sh merge-state"
status: next
priority: 39
created: 2026-12-22
milestone: factory-remote
---

# Статус pipeline в workflow.sh merge-state

Пункт 8 карточки `no-skip-for-time`. В iTeach 2026-12-19 лидер дважды просил влить
MR 209, а pipeline MR был красный: задача CI `api-types` упала. Лог упавшей задачи
принес владелец.

Правило `/lead` с 2026-12-22: лидер просит слияния только после зеленого pipeline,
который видел сам. Сейчас лидер не видит pipeline на закрытом хостинге.

## Что сделать

- `workflow.sh merge-state` сообщает статус pipeline ветки: `success`, `failed`,
  `running` или `unknown`. Для `failed` – имена упавших задач.
- Источник: `glab`, `gh` или токен только для чтения из окружения. Без доступа
  статус `unknown`, и лидер пишет владельцу, что pipeline не видит.
- GitHub и GitLab, как в `watch-merge`.

Готово, когда `merge-state` на ветке с упавшей задачей CI называет задачу, а без
токена отвечает `unknown`.
