---
title: "Runner требует git 2.40 или новее"
status: in-progress
priority: 3
created: 2026-12-20
milestone: factory-remote
---

# Runner требует git 2.40 или новее

Находка задачи `runner-checks-host-checkout`. `run_checks()` и `commit_attempt()`
отключают атрибуты дерева агента через `GIT_ATTR_SOURCE`. Git старше 2.40 не знает
эту переменную и молча берет атрибуты из дерева агента. Тогда атрибут агента
выбирает фильтр владельца на хосте, а runner ничего не сообщает.

## Запрос

Runner проверяет версию git до прогона. Если git старше 2.40, runner кончается
`error` с причиной, а не работает без защиты.

## Решения

- 2026-12-20: владелец поручил задачу через `/lead`.
- 2026-12-20: runner проверяет git хоста, то есть первый `git` в `PATH`. Git в
  образе docker не входит в задачу.
- 2026-12-20: проверка идет первой в прогоне, до карточки, настроек и песочницы.
  Обычный прогон и `--accept-only` проверяют версию одинаково.

## Что должно измениться

- Runner читает версию из вывода `git version` первым шагом прогона. Если git
  старше 2.40, runner кончается со статусом `error`. Агент не запускается, ветка
  задачи не появляется.
- Причина в `reason` называет найденную версию и минимальную версию 2.40.
- Runner понимает вывод с суффиксом: `git version 2.39.5 (Apple Git-154)`,
  `git version 2.40.0.windows.1`. Сборка разработчика `2.45.GIT` проходит.
  Мажорная версия 3 и выше проходит. Runner сравнивает версии как числа: 2.5
  старше 2.40 не считается, 2.100 проходит.
- Если вывод `git version` не читается, runner кончается `error`. Причина
  называет вывод git, а не исключение Python.
- Тест в `scripts/tests/test_runner.py` ловит отказ на старой версии. В имени
  теста есть `git_version`.
- `SETUP.md` называет минимальную версию git для runner.
- Оба слоя: `.claude/scripts/runner.py` и `template/.claude/scripts/runner.py`
  остаются одинаковыми.

## Что должно остаться

- Прогон на git 2.40 и новее работает как сейчас.

## Вне задачи

- Версия git в образе docker (`RUNNER_IMAGE`, `.claude/runner/Dockerfile`).

## Plan

### Context
`run_checks()` и `commit_attempt()` защищают хост от атрибутов дерева агента через
`GIT_ATTR_SOURCE`. Git старше 2.41 не знает эту переменную. Runner проверяет версию
git хоста до всех остальных шагов.
Depends on: –

### What to implement
1. В `runner.py` функция `git_version(text)` читает `(major, minor)` из вывода
   `git version` регулярным выражением `git version (\d+)\.(\d+)`; иначе `None`.
2. Функция `check_git()` кончается `RunError("git is not installed")`, если
   `shutil.which("git")` не находит git. Иначе она запускает `git version` через
   `run()` и кончается `RunError`, если git не ответил, вернул ненулевой код, вывод не читается или
   версия меньше `(2, 41)`. Причина называет вывод git и минимальную версию 2.41.
3. `Runner.execute()` вызывает `check_git()` первым шагом, до `lock()`.
4. Копия в `template/.claude/scripts/runner.py`.
5. Тесты в классе `RunnerTest` файла `scripts/tests/test_runner.py`: разбор строк `git_version` (суффиксы,
   `2.45.GIT`, 3.x, 2.5, 2.100, мусор) и прогон с поддельным `git` в `PATH`: 2.39 и
   нечитаемый вывод дают `error`, агент не запущен, ветки задачи нет ни в репозитории,
   ни на `origin`; 2.40.0 тоже дает `error`; 2.39 с `--accept-only` дает `error`;
   2.41.0 проходит. Поддельный
   `git` лежит в отдельном каталоге и попадает только в `PATH` runner. Все команды,
   кроме `git version`, он передает настоящему git.
6. `SETUP.md`, раздел `## Prerequisites`: git 2.41 или новее для runner.
   `template/WORKFLOW.md`, раздел `## Runner`: та же строка рядом с Python 3.9.

### Files
Edit:
- `.claude/scripts/runner.py` – `git_version()`, `check_git()`, вызов в `execute()`
- `template/.claude/scripts/runner.py` – копия
- `scripts/tests/test_runner.py` – тесты `git_version`
- `SETUP.md` – минимальная версия git
- `template/WORKFLOW.md` – минимальная версия git

### Constraints
- Обычный прогон и `--accept-only` проверяют версию одинаково.
- Git в образе docker не проверяется.
- Причина ошибки не содержит исключения Python.

### Verification
- `python3 -m unittest -v -k git_version scripts/tests/test_runner.py` запускает не
  меньше 2 тестов, все проходят.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит целиком.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py` пуст.

### Changes along the way
- Минимальная версия git – 2.41, а не 2.40. Git 2.40 научил только
  `git check-attr` читать атрибуты из дерева. Переменная `GIT_ATTR_SOURCE` и опция
  `--attr-source` появились в git 2.41 (RelNotes 2.41.0, строка 116). На git 2.40
  runner работал бы без защиты.
- `template/WORKFLOW.md`, раздел `## Runner`, называет git 2.41 рядом с Python 3.9.
