---
title: "Доверие к тестам: runner защищает тесты поведения"
status: in-progress
priority: 12
created: 2026-12-19
milestone: factory-remote
---

# Доверие к тестам: runner защищает тесты поведения

Агенты пишут сотни тестов: в iteach 534 теста frontend и 746 тестов backend. Тест
агента проверяет то, что агент понял, а не то, что просил владелец. Агент может
переписать упавший тест под свой код.

Два класса тестов:

- тесты поведения – из слов владельца: скрипт приемки лидера после приемки
  становится постоянной проверкой. Меняются только по решению владельца;
- юнит-тесты агента – рабочий инструмент агента, не спецификация.

Сейчас запрет менять тесты поведения записан только текстом в `/lead`. Сохраненная
проверка лежит среди обычных тестов, и отличить ее механически нельзя.

Решения владельца 2026-12-22: в этой задаче runner получает защиту и список
измененных тестов. Правила `/lead` (итог MR со списком тестов поведения, перенос
строк `[keep]`, полная проверка перед push) лидер правит вручную. В шаблоне ключ
`KEPT_CHECKS` пустой, и защита выключена.

## Что должно измениться

- Ключ `KEPT_CHECKS` в `.claude/workflow.conf`: пути относительно `CODE_DIR` через
  пробел, файл или папка. Пустое значение или нет ключа – защиты нет. В
  `template/.claude/workflow.conf` ключ есть, пустой, с комментарием. В этом
  репозитории ключ пустой: перенос сохраненных проверок в отдельную папку – карточка
  `kept-checks-layout`.
- Если ветка задачи относительно базы прогона изменила, удалила или переименовала
  файл, который был в базе и попадает под `KEPT_CHECKS`, статус результата
  `kept-check-changed`. `reason` называет эти файлы. Новые файлы под `KEPT_CHECKS`
  разрешены.
- При `kept-check-changed` runner не доставляет ветку и не открывает pull request.
  Работа агента сохраняется в `attempt/<slug>-<n>`. Код выхода runner не 0. Правило
  действует и для `--accept-only`.
- Изменение файла под `KEPT_CHECKS` коммитом владельца в базе до прогона не
  останавливает прогон.
- Поле `changed_tests` в `result.json` есть в каждом результате, по умолчанию пустой
  список. Элемент – `{"file": "<путь>", "change": "deleted"}` или
  `{"file": "<путь>", "change": "assertions"}`.
  - `deleted` – тестовый файл был в базе, ветка его удалила.
  - `assertions` – ветка убрала или изменила в тестовом файле базы строку, которая
    содержит `assert` или `expect`.
  - Тестовый файл – `test_*.py`, `*_test.py`, `*_test.go`, `*.test.<ext>`,
    `*.spec.<ext>` или любой файл в папке `tests/`, `test/`, `__tests__/`.
  - Новые тестовые файлы и только добавленные строки в список не входят.
- docstring `runner.py` и `template/WORKFLOW.md`, раздел «Runner», описывают ключ,
  статус и поле.

## Что должно остаться

- Прогон без изменений под `KEPT_CHECKS` доставляет ветку и кончается `finished`.
- Прогон без ключа `KEPT_CHECKS` работает как раньше.
- Другие статусы работают как раньше.
- `runner.py` и `workflow.sh` одинаковы в корне и в `template/`.
- Проверка проекта `RUNNER_CHECK` проходит.

## Вне задачи

- Правила `/lead` и итог MR: правка лидера вручную.
- Мутационное тестирование – в `code-audit`.

## Оценка

1 часть, runner около 45 минут, слияние 1 (pull request пакета).

## Plan

### Context
Runner (`.claude/scripts/runner.py`) доставляет ветку задачи после проверок. Тесты
поведения лежат среди обычных тестов, и runner не видит их изменений. Задача дает
runner ключ `KEPT_CHECKS`, статус `kept-check-changed` и поле `changed_tests`.
Depends on: –

### What to implement
1. `CONF_DEFAULTS` получает `KEPT_CHECKS: ""`. `load_settings()` читает ключ из
   настроек базы (`self.conf`), а не из рабочей копии. Значение – пути через пробел.
   `posixpath.normpath` приводит путь к форме git: `./a//b/` – `a/b`. Абсолютный
   путь, `.` или путь вне репозитория после нормализации – `RunError` статуса
   `error` до агента.
2. Метод `tree_changes(tip)`: `git diff --name-status -z --no-renames base tip` в
   репозитории инспекции (`self.inspection()`), без textconv и внешнего diff.
   Переименование дает `D` старого пути и `A` нового.
3. Метод `check_kept()`: файлы со статусом `M`, `D`, `T` под `KEPT_CHECKS` (путь
   равен элементу или лежит внутри папки элемента). Есть такие файлы – `RunError`
   статуса `kept-check-changed`, `reason` называет файлы. `A` разрешен. База –
   `self.base`, поэтому коммит владельца в базе до прогона не попадает в diff.
4. Метод `find_changed_tests()`: заполняет `result["changed_tests"]` по тому же diff.
   Тестовый файл – по имени (`test_*.py`, `*_test.py`, `*_test.go`, `*.test.<ext>`,
   `*.spec.<ext>`) или по папке пути (`tests`, `test`, `__tests__`). `D` –
   `deleted`. `M` и `T` – `git diff -U0 --no-ext-diff --no-textconv base tip --
   :(literal)<file>` в репозитории инспекции. Строка `-` после первого заголовка
   `@@` с `assert` или `expect` дает `assertions`; заголовок `--- a/<file>` не
   считается.
5. `execute()`: после `check_secret()` и до `accept_result()` вызвать
   `find_changed_tests()` и `check_kept()`. Это работает для прогона агента,
   `--accept-only` и `--accept-only --base attempt/...`. Работа сохраняется так:
   прогон агента – `save_attempt()` создает `attempt/<slug>-<n>`; `--accept-only` –
   песочница остается, как после `check-failed`; `--accept-only --base attempt/...`
   – ветка попытки уже есть и не меняется.
6. `result["changed_tests"] = []` в `__init__`.
7. Тесты в `scripts/tests/test_runner.py`: фальшивый агент меняет файлы по
   переменной `FAKE_FILES`; тесты на каждый пункт «Что должно измениться».
8. Список статусов `/retro` в `.claude/skills/retro/SKILL.md` и
   `template/.claude/skills/retro/SKILL.md` получает `kept-check-changed`.
9. docstring `runner.py`, `template/WORKFLOW.md` (раздел «Runner»: подраздел и
   строка таблицы статусов), `template/.claude/workflow.conf` и
   `.claude/workflow.conf`: ключ `KEPT_CHECKS=` с комментарием.
10. Копия `runner.py` в `template/.claude/scripts/`.

### Files
Edit:
- `.claude/scripts/runner.py` – ключ, статус, поле, docstring
- `template/.claude/scripts/runner.py` – копия корневого
- `scripts/tests/test_runner.py` – режим `FAKE_FILES` фальшивого агента, тесты
- `.claude/skills/retro/SKILL.md`, `template/.claude/skills/retro/SKILL.md` – статус
- `template/WORKFLOW.md` – раздел «Runner»
- `template/.claude/workflow.conf` – пустой `KEPT_CHECKS` с комментарием
- `.claude/workflow.conf` – пустой `KEPT_CHECKS` с комментарием

### Constraints
- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Ключ читается только из настроек базового коммита: агент не выключает защиту
  правкой `workflow.conf` в ветке.
- diff читает объекты только в репозитории инспекции: без настроек, атрибутов и
  хуков песочницы.
- Не менять правила `/lead`.

### Verification
- `python3 scripts/tests/test_runner.py` проходит. Новые тесты:
  - `test_kept_check_changed` – M, D, переименование, режимы `pr` и `local`:
    статус, файл в `reason`, нет ветки, нет push, нет `gh`, есть попытка;
  - `test_kept_check_new_file` – новый файл под `KEPT_CHECKS` дает `finished`;
  - `test_kept_check_changed_by_the_owner` – коммит владельца в базе дает `finished`;
  - `test_kept_check_takes_the_setting_of_the_base` – правка ключа в ветке не
    выключает защиту;
  - `test_kept_check_accept_only` – `--accept-only` и доставка попытки;
  - `test_no_kept_checks` – нет ключа или пустой ключ;
  - `test_kept_checks_refusals` – `/abs`, `..`, `./` дают `error` до агента и
    `changed_tests: []`;
  - `test_changed_tests`, `test_changed_tests_of_a_failed_run`, `test_is_test_file`.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит целиком.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py` пуст;
  `diff .claude/scripts/workflow.sh template/.claude/scripts/workflow.sh` пуст.
- `grep -x 'KEPT_CHECKS=' template/.claude/workflow.conf .claude/workflow.conf`
  находит строку в каждом файле.

### Changes along the way
- Проверка `KEPT_CHECKS` идет до проверок после прогона: измененная спецификация
  делает их ответ бесполезным. При изменении сохраненной проверки и упавшем тесте
  статус `kept-check-changed`.
- Переименованный тестовый файл в `changed_tests` – `deleted`: путь базы исчез.
- `.context/blueprint.md` не называет `KEPT_CHECKS` в потоке настроек runner:
  кандидат для `/sync`, файл правится только после согласия владельца.
