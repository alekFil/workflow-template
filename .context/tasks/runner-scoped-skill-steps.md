---
title: "Runner: шаг /go через навык с префиксом template:"
status: rejected
priority: 12
created: 2026-12-22
milestone: factory-remote
---

# Runner: шаг /go через навык с префиксом template:

Находка `/code-review` в задаче `runner-incomplete`. Runner засчитывает шаг только
по точному имени `polish` или `code-review` во входе `Skill`. В этом репозитории
Claude Code показывает агенту навыки `template:polish` и `template:code-review`,
когда задача правит файлы в `template/`. Если агент вызовет `template:polish`,
runner даст `incomplete`, хотя шаг прошел.

Сейчас `/go` шагов 5 и 6 называет вход `skill: polish` и `skill: code-review`
явно. Нужно решение владельца: засчитывать `template:<шаг>` в этом репозитории
или оставить точное имя и проверить на прогоне, что агент берет имя из `/go`.

## Reason

2026-12-22, решение владельца: runner засчитывает шаг только по точному имени
`polish` и `code-review`. Шаг 5 и шаг 6 `/go` называют имя явно, и агенты 2 прогонов
2026-12-22 вызвали именно `polish` и `code-review`. Ложный `incomplete` лидер
снимает доставкой попытки через `--accept-only`.
