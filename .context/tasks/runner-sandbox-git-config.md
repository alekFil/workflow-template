---
title: "Runner: git на хосте не читает настройки git из песочницы агента"
status: next
priority: 2
created: 2026-12-20
milestone: factory-remote
---

# Runner: git на хосте не читает настройки git из песочницы агента

Runner запускает `git status` на хосте в клоне `work` песочницы: `unfinished()` и
`not_closed()` в `runner.py`. Агент может писать в `work/.git/config`. Настройка
`core.fsmonitor` или `filter.*.clean` в этом файле запускает команду на хосте, вне
контейнера `RUNNER_ISOLATION=docker`. Режим `--accept-only` вызывает ту же проверку
на песочнице, которую агент мог изменить.

Находка `/code-review` задачи `runner-accept-only`, 2026-12-20.

## Нужно

- Команды git Runner на клонах песочницы не исполняют команды из настроек git
  агента: проверка идет в контейнере или с отключенными опасными настройками.
- Тест: `core.fsmonitor` в `work/.git/config` не запускает команду на хосте, в
  обычном прогоне и в `--accept-only`.

Готово, когда тест с `core.fsmonitor` в песочнице проходит в обоих режимах.
