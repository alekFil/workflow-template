---
title: "Runner делает checkout файлов агента без атрибутов и хуков"
status: in-progress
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

## Что должно измениться

- Папки проверок (`check-before`, `check-after`) берут атрибуты файлов из коммита,
  от которого начался прогон, а не из дерева агента. Атрибут, который добавил или
  изменил агент, не выбирает фильтр и не меняет окончания строк в этих папках.
- `checkout` в папках проверок не запускает хуки владельца: ни `.git/hooks` клона,
  ни глобальный `core.hooksPath`.
- Тест в `scripts/tests/test_runner.py` ловит фильтр из атрибутов агента и
  `post-checkout` владельца в папках проверок.

## Что должно остаться

- Атрибуты владельца из базы прогона действуют в папках проверок: фильтр владельца
  (например `filter=lfs`) работает, окончания строк по `eol` такие же, как у
  владельца. Проверки «до» и «после» видят файлы одинаково.
- Хуки и атрибуты в песочнице агента (`work`) и коммит попытки работают как
  сейчас.
- Прогон с глобальными фильтрами и хуками владельца кончается `finished`.
- Все тесты `RUNNER_CHECK` проходят.

## Решения

- 2026-12-20, по рекомендации лидера: атрибуты для проверок дает база прогона, а не
  пустое дерево, как у попытки. Пустое дерево ломает проекты с LFS и `eol`: тесты
  увидели бы файлы-указатели и другие окончания строк.

## Вне задачи

- Попытка (`save_attempt()`) и песочница агента.
- Глобальные настройки владельца, кроме хуков: `core.attributesFile`, фильтры,
  которые выбирают атрибуты владельца.

## Plan

### Context

`run_checks()` в `.claude/scripts/runner.py` клонирует источник в `check-before` и
`check-after` и делает `checkout` на хосте. Сейчас git берет атрибуты из дерева
коммита и запускает хуки по `core.hooksPath` владельца или `.git/hooks` клона.
Depends on: `commit_attempt()` уже использует `GIT_ATTR_SOURCE` и
`core.hooksPath=/dev/null`.

### What to implement

1. `git_local()` принимает `env` и передает его в `git()`.
2. `run_checks()` запускает `clone`, `checkout` и `clean` с
   `-c core.hooksPath=<os.devnull>` и `GIT_ATTR_SOURCE=<self.base>`. База есть в обоих
   источниках: `tip` – потомок базы.
3. Тест `test_checks_take_attributes_of_the_base`: глобальная конфигурация владельца
   (`GIT_CONFIG_GLOBAL`) задает `core.hooksPath` с `post-checkout` и фильтры
   `owner` и `trap`. Хук и фильтры пишут `$PWD` в лог. База несет
   `*.dat filter=owner`, `*.crlf text eol=crlf`, `data.dat` и `lines.crlf`. Новый
   режим агента добавляет `*.txt filter=trap` и `*.crlf -text`, `tip` содержит
   `greeting.txt`. Прогон кончается `finished`. Строки `owner` есть в обеих папках
   проверок. Строк `trap` и `post-checkout` из папок проверок нет. Проверка задачи
   видит `lines.crlf` с CRLF.
4. Та же правка в `template/.claude/scripts/runner.py`.

### Files

Edit:
- `.claude/scripts/runner.py` – `git_local()`, `run_checks()`
- `template/.claude/scripts/runner.py` – та же правка
- `scripts/tests/test_runner.py` – новый режим `FAKE_CLAUDE` и новый тест

### Constraints

- `save_attempt()`, `commit_attempt()` и песочница агента не меняются.
- Глобальные фильтры и `core.attributesFile` владельца не отключаются.

### Verification

- `python3 scripts/tests/test_runner.py` проходит, новый тест падает без правки.
- Весь `RUNNER_CHECK` из `.claude/workflow.conf` проходит.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py` пуст.

### Changes along the way

- Тест: агент меняет `*.crlf` на `text eol=lf`, а не на `-text`. С `-text` файл
  `lines.crlf` в `work` остается измененным, и прогон не кончается.

## Находки

- `/code-review`: на git старше 2.40 `GIT_ATTR_SOURCE` не действует, runner не
  проверяет версию git. Это касается и `commit_attempt()`. → runner-git-version
