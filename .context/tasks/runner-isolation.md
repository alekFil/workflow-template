---
title: "Runner: изоляция агента без Docker"
status: next
priority: 18
created: 2026-12-17
milestone: factory-project
---

# Runner: изоляция агента без Docker

Runner запускает лидер, то есть Claude. Доступ Runner к Docker равен доступу root
для Claude. На серверах без Docker (devbox владельца с 2026-12-26: контейнер, выход
наружу через squid) нужна изоляция без прав root. При `RUNNER_ISOLATION=none` агент
читает скрипт приемки и `~/.claude` лидера, действует от имени лидера и меняет
окружение вне клона.

Нужно:

- Runner поддерживает способ изоляции без прав root. Способ выбирает настройка
  `RUNNER_ISOLATION` в `workflow.conf`.
- Агент видит клон задачи и каталог журнала. Домашний каталог владельца, ключи SSH,
  вход `gh` и `~/.claude` лидера ему не видны.

Варианты по порядку проверки: `srt` из `@anthropic-ai/sandbox-runtime`, отдельный
пользователь Linux, Sysbox на хосте. Оценка 2026-12-28: проба `srt` ручная, код в
`runner.py` пишется, только если `srt` не подошел. `/sandbox` Claude Code не
подходит: он ограничивает только Bash.

Подробности, ссылки и кандидаты: `.context/discussions/2027-01-01-roadmap.md`,
раздел «runner-isolation»; `.context/discussions/2026-12-18-roadmap.md`, раздел
«runner-isolation». Связано: `runner-accept-hidden`.

Готово, когда задача из приемки `runner-single-task` прошла с новым способом на
сервере без доступа к Docker, а проверка изнутри не нашла файлов владельца и входа в
GitHub.

Вне задачи: очередь и параллельные запуски.
