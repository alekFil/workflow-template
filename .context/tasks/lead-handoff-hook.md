---
title: "Передача лидера и хук SessionStart"
status: in-progress
priority: 13
created: 2026-12-21
milestone: factory-remote
---

# Передача лидера и хук SessionStart

В цепочке iTeach 2026-12-20 контекст лидера вырос до 811 тысяч токенов. Причина:
в `~/.claude/settings.json` владельца стоит `"autoCompactWindow": 1000000`, поэтому
сжатие ждет почти 1M токенов. `/clear` дает только владелец. Сжатие теряет детали:
решения владельца, номера MR, состояние пакета. Лидер ieha-z 2026-12-19 после
сжатия перешел на английский.

Решение владельца 2026-12-21: в iTeach порог сжатия 200 тысяч. Порог 100 тысяч не
подходит: свежая сессия лидера начинается с 70 тысяч.

Решения владельца 2026-12-22:

- шаблон ставит `autoCompactWindow` 400 000 по умолчанию и описывает порог в
  `template/WORKFLOW.md`;
- файл передачи – `.context/notes/handoff.md`: папка `.context/notes/` не в git,
  файл не попадает в MR;
- правило `/lead` «писать передачу после `/close` и после задачи пакета» лидер
  правит вручную. Эта задача – хук, настройки и установка.

## Что должно измениться

- Скрипт хука в `.claude/scripts/` обоих слоев, одинаковый. Хук `SessionStart`
  при `source` `compact` или `clear` печатает в stdout JSON:
  `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
  "..."}}`.
  - Первая строка контекста – строка `CLAUDE.md` проекта с `Communication:`.
  - Дальше идет текст `.context/notes/handoff.md`.
  - Контекст не длиннее 10 000 символов: длинный файл передачи обрезается.
  - Если файла передачи нет, хук ничего не печатает.
  - При `source` `startup` и `resume` контекст файла передачи не попадает в сессию.
  - Хук всегда кончается с кодом 0.
  - Хук находит проект по `CLAUDE_PROJECT_DIR`.
- `.claude/settings.json` вызывает хук на `SessionStart` для `compact` и `clear` и
  ставит `"autoCompactWindow": 400000`.
  - Корень этого репозитория получает такой файл.
  - Новая установка шаблона (`scripts/install.sh`) пишет такой файл. Если владелец
    выбрал скрыть ассистента в коммитах, файл содержит и `attribution`, как сейчас.
  - Если у проекта уже есть `.claude/settings.json`, установка сохраняет его ключи и
    значения и добавляет хук. Ключ `autoCompactWindow` добавляется, только если его
    нет.
- `template/WORKFLOW.md` описывает файл передачи, хук, порог 400 000 и как поменять
  порог.

## Что должно остаться

- Установка без своего `.claude/settings.json` и с ним работает, как раньше, кроме
  новых ключей.
- `install.sh` обновления, `uninstall.sh` и их тесты работают.
- Проверка проекта `RUNNER_CHECK` проходит.

## Вне задачи

- Обновление уже установленных проектов (`install.sh` в режиме обновления):
  карточка `update-settings-hook`.
- Правило `/lead` о файле передачи: правка лидера вручную.

## Оценка

1 часть, runner около 45 минут, слияние 1 (pull request пакета).

## Plan

### Context
Хук `SessionStart` возвращает лидеру файл передачи после сжатия и после `/clear`.
Установка шаблона пишет `.claude/settings.json` с хуком и порогом сжатия 400 000.
Depends on: –

### What to implement
1. Скрипт `.claude/scripts/session-handoff.py` в обоих слоях, файлы одинаковые.
   Скрипт читает JSON события из stdin и берет `source`. При `compact` и `clear`
   скрипт читает `$CLAUDE_PROJECT_DIR/.context/notes/handoff.md`. Без переменной
   скрипт берет `cwd` события, затем текущую папку. Контекст – строка `CLAUDE.md` с
   `Communication:`, затем текст передачи. Контекст обрезан до 10 000 символов,
   метка обрезки входит в лимит. Нет файла, пустой файл, другой `source`, ошибка
   чтения – вывода нет. Код выхода всегда 0. Если `CLAUDE.md` нет или в нем нет
   строки `Communication:`, контекст – только текст передачи.
2. Корень репозитория получает `.claude/settings.json`: `autoCompactWindow` 400000
   и хук `SessionStart` с `matcher` `compact|clear`. Команда хука –
   `f="$CLAUDE_PROJECT_DIR/.claude/scripts/session-handoff.py"; [ -f "$f" ] &&
   python3 "$f" || true`. После `uninstall.sh` скрипта нет, и хук в своем файле
   проекта молча ничего не делает.
3. `scripts/install.sh`, новая установка:
   - нет `.claude/settings.json` – установка пишет файл из пункта 2, с
     `attribution` при скрытии ассистента; файл идет в манифест строкой `installer`;
   - файл есть – `python3` добавляет хук, если такой команды еще нет, и
     `autoCompactWindow`, если ключа нет. Остальные ключи остаются. Запись идет через
     временный файл и `mv`. Файл не идет в манифест. Нет `python3`, файл не JSON или
     файл – симлинк: файл остается, установка печатает, что добавить вручную;
   - сообщение «Kept if they exist» (`install.sh`) говорит, что установка добавляет
     хук в `.claude/settings.json`;
   - сообщение про `attribution` для своего файла остается, как раньше.
4. Тест хука `scripts/tests/test_session_handoff.py`; тест входит в `RUNNER_CHECK`.
5. Тесты установки: `install-agent.sh` (новый файл равен корневому
   `.claude/settings.json`, файл с `attribution`, свой файл, свой
   `autoCompactWindow`, свой файл не JSON), `install-update.sh` (строка `installer`
   в манифесте без `attribution`, удаление `uninstall.sh`).
6. `template/WORKFLOW.md`: раздел о файле передачи, хуке и пороге. `SETUP.md`:
   установка в свой проект добавляет хук в `.claude/settings.json`.

### Files
Create:
- .claude/scripts/session-handoff.py
- template/.claude/scripts/session-handoff.py
- .claude/settings.json
- scripts/tests/test_session_handoff.py

Edit:
- scripts/install.sh – запись и слияние `.claude/settings.json`, сообщения
- scripts/tests/install-agent.sh – случаи настроек
- scripts/tests/install-update.sh – манифест без `attribution`
- .claude/workflow.conf – тест хука в `RUNNER_CHECK`
- template/WORKFLOW.md – раздел «Handoff after compaction»
- SETUP.md – «Install into an existing project»
- .context/tasks/hook-enforcement.md – находка о `template/.claude/settings.json`
- .context/tasks/update-settings-hook.md – новая карточка: обновление и take-over

### Constraints
- `template/.claude/settings.json` не создавать: установка копирует `.claude/`
  шаблона целиком и перезапишет файл проекта.
- Режим обновления и `--take-over` в `install.sh` не трогать (карточка
  `update-settings-hook`).
- `/lead` не править.

### Verification
- `python3 scripts/tests/test_session_handoff.py` проходит.
- `cmp .claude/scripts/session-handoff.py template/.claude/scripts/session-handoff.py`
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит.
- Тест хука проверяет ключи корневого `.claude/settings.json`: `matcher`
  `compact|clear`, команду, `autoCompactWindow` 400000.
- `install-agent.sh` сравнивает файл новой установки с корневым файлом.

### Changes along the way
- `/check-plan`: 7 замечаний подтверждены, план исправлен: защита команды хука после
  `uninstall.sh`, `SETUP.md`, проверка ключей настроек, take-over вне задачи, пути
  ошибок слияния, карточка `update-settings-hook`, находка в `hook-enforcement`.
- `/polish`: слияние настроек перенесено из `install.sh` в
  `session-handoff.py --settings <path> [--hide-commits]`. Фрагмент настроек живет
  в одном месте, тест сверяет с ним корневой `.claude/settings.json` и образец в
  `template/WORKFLOW.md`. Карточка `update-settings-hook` вызывает тот же режим.
- Хук в своем файле проекта ищется по пути скрипта, а не по строке команды.
- `/code-review`: файл настроек с JSON `null` установка не трогает.
- Без `python3` новая установка пишет только `attribution`, как раньше, и печатает,
  что хук нужно добавить вручную.

## Находки

- Карточки `update-settings-hook` нет, хотя карточка ссылается на нее. →
  update-settings-hook
- `hook-enforcement` п. 4 предлагает `template/.claude/settings.json`: установка
  перезапишет файл проекта. → hook-enforcement
- `/code-review`: после `uninstall.sh` свой файл проекта сохраняет хук и
  `autoCompactWindow` 400 000. → update-settings-hook
