---
title: "Runner делает checkout файлов агента без атрибутов и хуков"
status: next
priority: 4
created: 2026-12-20
milestone: factory-remote
---

# Runner делает checkout файлов агента без атрибутов и хуков

Находка задачи `runner-save-attempt`. `run_checks()` клонирует результат агента в
`check-before` и `check-after` и делает `checkout` на хосте через `git_local`. Git
владельца читает при этом `.gitattributes` из дерева агента. Атрибут агента выбирает
фильтр из глобальной конфигурации владельца, например `filter=lfs`, и `git-lfs smudge`
работает на хосте с файлами агента. Глобальный `core.hooksPath` владельца запускает
`post-checkout` на хосте, в том числе при `RUNNER_ISOLATION=docker`.

Попытка (`save_attempt()`) уже делает `checkout` с `GIT_ATTR_SOURCE` пустого дерева и
`core.hooksPath=/dev/null`.

## Запрос

`checkout` в папках проверок идет без атрибутов дерева агента и без хуков владельца.
Тест runner ловит фильтр и `post-checkout` владельца.
