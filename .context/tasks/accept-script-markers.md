---
title: "Runner читает строки проверки «до»: сломанный скрипт приемки не запускает агента"
status: in-progress
priority: 3
created: 2026-12-19
milestone: factory-remote
depends: runner-accept-only
---

# Runner читает строки проверки «до»: сломанный скрипт приемки не запускает агента

Runner запускает скрипт приемки на базе до работы агента (`judge_before` в
`runner.py`). Runner проверяет только код выхода: скрипт должен упасть. На каких
строках скрипт упал, Runner не смотрит.

В iteach 2026-12-18 3 прогона из 6 закончились `check-failed` из-за скриптов
лидера, а не кода агента: `helper-overall-progress`, `remove-disconnected-folder`,
`small-ui-texts`, всего $20.31 и 74 минуты. В каждом логе «до» уже была строка
`FAIL должно остаться: тесты экранов frontend`: в чистой копии не было
`node_modules`. Строка «должно остаться» на базе обязана проходить. Runner увидел
код 1 и запустил агента.

Второй случай, iteach 2026-12-19, `session-phone-layout`: лидер запустил Runner до
конца второго мнения по скрипту. Второе мнение нашло 8 пробелов. Runner уже загрузил
старый скрипт. Правило `/lead` такой запуск запрещает, но правило в тексте не
остановило лидера.

Карточка содержит механику Runner и `workflow.sh`. Правила лидера по скрипту
приемки – карточка `lead-accept-rules`.

## Решения

- 2026-12-20, владелец: карточку `accept-script-markers` разделили на две. Эта
  карточка – механика Runner и `workflow.sh`, карточка `lead-accept-rules` – текст
  правил лидера.
- 2026-12-20, лидер, по умолчанию: метку `<slug>.accept.ok` требует каждый скрипт
  приемки, с маркерами и без маркеров. Метка нужна для запуска агента и для режима
  `--accept-only`.
- 2026-12-20, лидер, по умолчанию: после `finished` Runner удаляет метку вместе со
  скриптом.

## Что должно измениться

### Маркеры строк

Строка проверки – строка вывода скрипта приемки (stdout или stderr) такого вида:

```text
FAIL [new] поле «Имя ученика» в одну строку
OK [keep] тесты frontend
```

- Строка начинается с `OK` или `FAIL`, потом пробел, потом маркер `[new]` или
  `[keep]`, потом пробел и текст проверки. Остальные строки вывода Runner не читает.
- `[new]` – должно появиться: на базе падает, после задачи проходит.
- `[keep]` – должно остаться: проходит и на базе, и после задачи.
- Скрипт с маркерами – скрипт, который вывел хотя бы одну строку проверки.

### Проверка «до» для скрипта с маркерами

Runner останавливается до запуска агента со статусом `accept-broken`, если:

- упала хотя бы одна строка `[keep]`;
- не упала ни одна строка `[new]`.

`reason` называет текст упавших строк `[keep]` или говорит, что ни одна строка
`[new]` не упала. Режим `--accept-only` проверяет «до» так же.

Скрипт с маркерами, который на базе выходит с кодом 0, тоже получает
`accept-broken`. Таймаут и коды 126, 127 остаются ошибкой запуска, как сейчас.

### Проверка «после» для скрипта с маркерами

Проверка проходит, только если код выхода 0 и нет ни одной строки `FAIL`. Иначе
статус `check-failed`, как сейчас.

### Поле `failed` в `result.json`

Проверка `task` в списке `checks` получает поле `failed`:

```json
{
  "name": "task",
  "before": 1,
  "after": 0,
  "failed": {
    "before": {"new": ["поле «Имя ученика» в одну строку"], "keep": []},
    "after": {"new": [], "keep": []}
  }
}
```

- В списках стоит текст проверки после маркера, без пробелов по краям.
- Этап, который не запускался, равен `null`.
- Для скрипта без маркеров `failed` равно `null`.

### Скрипт без маркеров

Скрипт без маркеров работает как сейчас: Runner проверяет только код выхода.

### Метка проверенного скрипта

- Новая команда `workflow.sh accept-ok <slug>` пишет файл
  `<TASKS_DIR>/<slug>.accept.ok`. Первое слово файла – хеш SHA-256 байтов
  `<slug>.accept.sh` в шестнадцатеричном виде. Если скрипта нет, команда выходит с
  ошибкой.
- Runner перед запуском агента и перед режимом `--accept-only` сверяет хеш. Если
  скрипт есть, а метки нет или хеш не совпадает, Runner останавливается со статусом
  `accept-unreviewed`. `reason` называет причину: нет метки или скрипт изменен после
  метки. Агент не запускается.
- Без скрипта приемки (только `RUNNER_CHECK`) метка не нужна.
- После `finished` Runner удаляет метку вместе со скриптом. Если скрипт изменился во
  время прогона, Runner оставляет и скрипт, и метку.
- `.gitignore` обоих слоев не хранит в git файлы `<slug>.accept.ok`.

### Документы

- `runner.py` обоих слоев: описание в начале файла называет маркеры и метку.
- `workflow.sh` обоих слоев: описание команды `accept-ok` в начале файла.
- `template/WORKFLOW.md`, раздел «Runner»: маркеры, команда `accept-ok`, статусы
  `accept-broken` и `accept-unreviewed` в таблице статусов.
- `/lead` обоих слоев:
  - раздел «Acceptance rules» называет формат строки с маркерами;
  - шаг 5 кончается командой `workflow.sh accept-ok <slug>` после второго мнения и
    исправления скрипта;
  - раздел «After `check-failed`»: `accept-ok` после второго мнения по правке, до
    `--accept-only`.
- `.claude/rules/artifacts.md` обоих слоев: файл `<slug>.accept.ok` рядом со
  скриптом, не в git.
- `/retro` обоих слоев: новые статусы в списке статусов прогона.

## Что должно остаться

- Скрипт без маркеров: проверка «до» и «после» по коду выхода, как сейчас. Скрипт,
  который проходит на базе, по-прежнему дает `error`.
- `runner.py` и `workflow.sh` одинаковы в корне и в `template/`.
- Все тесты `scripts/tests/` проходят. Новое поведение покрыто тестами в
  `scripts/tests/test_runner.py`.
- Режим `--accept-only`, флаг `--base`, режим `docker` работают как сейчас.

## Вне задачи

- Правила лидера из карточки `lead-accept-rules`: лимит прогонов, правки скрипта
  после прогона, публичный контракт, пороги.
- Хуки, которые запрещают правку скрипта (`hook-enforcement`).
- Кэш проверок «до» (`runner-check-cache`).

## Plan

### Context

Runner (`.claude/scripts/runner.py`) судит скрипт приемки только по коду выхода.
Задача добавляет строки проверки с маркерами `[new]` и `[keep]`, статус
`accept-broken` для сломанного скрипта, метку `<slug>.accept.ok` и статус
`accept-unreviewed` для скрипта без второго мнения.
Depends on: `runner-accept-only` (закрыта).

### What to implement

1. `runner.py`: функция `read_marks(text)` читает строки вида
   `^(OK|FAIL) \[(new|keep)\] (.*)$` из stdout и stderr. Результат – `None`, если
   строк нет, иначе `{"new": [...], "keep": [...]}` с текстом упавших строк без
   пробелов по краям.
2. `runner.py`: `run_check` для проверки `task` хранит результат `read_marks` по
   этапам в `self.marks`. Поле `failed` проверки `task` всегда есть: `null` для
   скрипта без маркеров; иначе по этапам, этап без запуска – `null`, этап без строк –
   пустые списки.
3. `runner.py`: `judge_before` для скрипта с маркерами. Сначала таймаут и коды 126,
   127 – `error`, как сейчас. Потом `accept-broken`, если упала строка `[keep]`
   (`reason` называет тексты), если не упала ни одна строка `[new]`, или если код
   выхода 0. `judge_before` становится методом экземпляра.
4. `runner.py`: `accept_result` для скрипта с маркерами принимает проверку `task`
   только при коде 0 и без строк `FAIL`. `reason` `check-failed` добавляет тексты
   упавших строк.
5. `runner.py`: `load_checks` при наличии скрипта читает `<slug>.accept.ok` и
   сверяет первое слово с SHA-256 байтов скрипта. Нет метки или хеш другой –
   `RunError(..., "accept-unreviewed")`, агент не запускается. Режим
   `--accept-only` проверяет так же.
6. `runner.py`: `clean_up` после `finished` удаляет метку вместе со скриптом. Если
   скрипт изменился во время прогона, скрипт и метка остаются.
7. `workflow.sh`: команда `accept-ok <slug>` пишет `<TASKS_DIR>/<slug>.accept.ok`
   в формате `sha256sum`; без скрипта – код 1; slug вне `[a-z0-9-]` – код 2.
   `sha256sum`, иначе `shasum -a 256`. Справка неизвестной команды печатает шапку
   файла до первой строки без `#`, а не жестким диапазоном `sed -n '2,23p'`.
8. Копии в `template/.claude/scripts/` одинаковы с корнем.
9. Тесты в `scripts/tests/test_runner.py`: хелпер `write_accept` пишет скрипт и
   метку через `workflow.sh accept-ok`. Все записи `ACCEPT` в тестах идут через
   `write_accept`, кроме тех, что проверяют отсутствие метки. `.gitignore` фикстуры
   получает строку `.context/tasks/*.accept.ok`. Проверки в тестах получают поле
   `failed`. Новые тесты: команда `accept-ok`, `accept-unreviewed` (нет метки,
   другой хеш, режим `--accept-only`), маркеры в `finished`, `accept-broken` (упал
   `[keep]`, не упал `[new]`, код 0, режим `--accept-only`), `check-failed` по строке
   `FAIL` при коде 0, строки в stderr, скрипт изменен во время прогона (скрипт и
   метка остались), юнит-тест
   `read_marks`.
10. Документы: описание в начале `runner.py` и `workflow.sh`, раздел «Runner» в
    `template/WORKFLOW.md`, `/lead` (Acceptance rules, шаг 5, After `check-failed`),
    `artifacts.md`, `/retro`, `.gitignore` обоих слоев.

### Files

Edit:

- `.claude/scripts/runner.py`, `template/.claude/scripts/runner.py` – маркеры,
  метка, статусы
- `.claude/scripts/workflow.sh`, `template/.claude/scripts/workflow.sh` – команда
  `accept-ok`
- `scripts/tests/test_runner.py` – тесты
- `template/WORKFLOW.md` – раздел «Runner»
- `.claude/skills/lead/SKILL.md`, `template/.claude/skills/lead/SKILL.md`
- `.claude/rules/artifacts.md`, `template/.claude/rules/artifacts.md`
- `.claude/skills/retro/SKILL.md`, `template/.claude/skills/retro/SKILL.md`
- `.gitignore`, `template/.gitignore`

### Constraints

- Obvious bug or tech debt directly on the path: fix and document in "Changes along
  the way".
- Скрипт без маркеров: поведение по коду выхода не меняется.
- Правила лидера из карточки `lead-accept-rules` вне задачи.
- Проверка `project` не получает поле `failed`.

### Verification

- `python3 scripts/tests/test_runner.py` проходит.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит целиком.
- `diff` корня и `template/` для `runner.py` и `workflow.sh` пуст.
- `grep -rn '—'` по измененным файлам пуст.
- `bash .claude/scripts/workflow.sh` печатает строку `accept-ok` и последнюю строку
  шапки («Generated files are never edited by hand...»).
- `git check-ignore .context/tasks/x.accept.ok` проходит; `template/.gitignore`
  содержит ту же строку.

### Changes along the way

- `runner.py`, `worktree_changes`: индекс клона копируется через `shutil.copy2`, а не
  `shutil.copyfile`. Копия без времени индекса скрывала от git правку в ту же секунду
  с тем же размером файла. Тест `test_accept_only_takes_only_its_own_commit` падал
  в полном наборе после нового хелпера `write_accept`.
- `reason` статуса `check-failed` называет тексты упавших строк:
  `failed checks: task ([keep] <текст>)`.
- `workflow.sh accept-ok` с slug вне `[a-z0-9-]` выходит с кодом 2.
- `workflow.sh` без команды печатает шапку файла до первой строки без `#`.
