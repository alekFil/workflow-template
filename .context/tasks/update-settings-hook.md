---
title: "Хук передачи и порог сжатия при обновлении и take-over"
status: in-progress
priority: 11
created: 2026-12-22
milestone: factory-remote
---

# Хук передачи и порог сжатия при обновлении и take-over

Задача `lead-handoff-hook` добавила хук `SessionStart` и `autoCompactWindow` 400 000
только в новую установку `install.sh`. Проект, который получает шаблон через
`install.sh` в режиме обновления (`workflow.sh update`) или через `--take-over`,
получает скрипт `.claude/scripts/session-handoff.py`, но не получает хук в
`.claude/settings.json`. `uninstall.sh` убирает `.claude/settings.json` только
целиком и только когда файл создала установка и его никто не менял. Во всех других
случаях хук и порог остаются после удаления workflow.

## Что должно измениться

- Обновление и `--take-over` добавляют хук и порог в `.claude/settings.json` по
  правилам новой установки: ключи проекта остаются, хук добавляется, если ни один
  хук `SessionStart` не запускает `session-handoff.py`, `autoCompactWindow`
  добавляется, только если ключа нет. Файла нет – обновление и `--take-over`
  создают его.
- Обновление, у которого нет других изменений, но в `.claude/settings.json` нет хука
  или порога, не пишет «Nothing to update»: оно добавляет их и делает коммит, как
  любое обновление.
- Обновление, у которого все уже есть, по-прежнему пишет «Nothing to update» и не
  создает ветку.
- Сводка обновления и сводка `--take-over` называют изменение
  `.claude/settings.json`.
- Если `.claude/settings.json` – ссылка, не JSON или нет `python3`, обновление и
  `--take-over` не падают: файл остается как есть, сводка говорит, что хук нужно
  добавить вручную (`WORKFLOW.md`, «Handoff after compaction»), как новая
  установка.
- Установка, обновление и `--take-over` записывают в манифест, что
  `autoCompactWindow` добавила установка. Формат записи выбирает исполнитель.
- `uninstall.sh` убирает из `.claude/settings.json`:
  - запись хука, которая запускает `session-handoff.py`; пустые после этого
    `SessionStart` и `hooks` тоже уходят;
  - `autoCompactWindow`, если манифест говорит, что ключ добавила установка, и
    значение все еще 400 000.
- Файл, который создала установка, а проект потом дополнил своими ключами,
  `uninstall.sh` не удаляет: из него уходят только хук и порог, ключи проекта
  остаются.

## Что остается

- Файл, который создала установка и который никто не менял, `uninstall.sh` удаляет
  целиком, как сейчас.
- Ключи проекта в `.claude/settings.json` остаются при установке, обновлении,
  `--take-over` и удалении: свой `autoCompactWindow` проекта, свои хуки, другие ключи.
- `autoCompactWindow`, который проект поменял после установки, `uninstall.sh` не
  трогает.
- Новая установка ведет себя как сейчас; тесты `scripts/tests/install-agent.sh` и
  `scripts/tests/install-update.sh` проходят.
- `uninstall.sh` не делает коммит, как сейчас.

## Вне задачи

- Проекты, установленные до этой задачи: манифест не знает, чей у них
  `autoCompactWindow`, поэтому `uninstall.sh` оставляет ключ. Хук `uninstall.sh`
  убирает и у них.
- `.claude/settings.local.json` не трогаем.

## Решения

Решения лидера 2026-12-23, по рекомендации; владелец подтверждает их «да» на прогон:

- запись хука узнаем по команде, которая запускает `session-handoff.py`, поэтому в
  манифест ее не пишем; в манифест пишем только факт, что `autoCompactWindow`
  добавила установка;
- `uninstall.sh` убирает порог, только если значение все еще 400 000: другое
  значение выбрал владелец проекта;
- файл установки, дополненный проектом, не удаляем, а чистим от своих ключей.

## Оценка

1 часть, Runner около 40 мин, 1 слияние у владельца.

## Plan

### Context

`install.sh` добавляет хук `SessionStart` и `autoCompactWindow` только в новую
установку. Обновление, `--take-over` и `uninstall.sh` о них не знают.
Depends on: `lead-handoff-hook` (скрипт `session-handoff.py`, режим `--settings`).
Data volume: –

### What to implement

1. `session-handoff.py --settings` печатает в stdout, что добавил: строку `hook`
   и строку `autoCompactWindow`, каждую при добавлении. Вывод идет только после
   успешной записи; при коде 1 вывод пуст. Код возврата прежний.
2. Запись в манифесте: строка `installer-key autoCompactWindow .claude/settings.json`.
   Новая установка пишет ее, если скрипт напечатал `autoCompactWindow`. Новая
   установка перехватывает stdout скрипта: в ее выводе нет строк `hook` и
   `autoCompactWindow`.
3. `install.sh`, функция `plan_settings`: копия `.claude/settings.json` во временной
   папке, скрипт шаблона `--settings` на копии. Результат: `changed`, `same` или
   `manual` (ссылка, не обычный файл, нет `python3`, код 1). Строки манифеста:
   - `installer <hash>` – если файла не было, или старый хеш установщика совпадает с
     текущим файлом; иначе старая строка остается;
   - `installer-key` – из старого манифеста или если скрипт добавил порог.
4. Обновление: `plan_settings` до проверки «Nothing to update»; `changed` – это
   изменение. Применение копирует файл до манифеста. Сводка называет изменение или
   печатает заметку `manual`, как новая установка. При `manual` ветка «Nothing to
   update» тоже печатает заметку.
5. `--take-over`: то же, старого манифеста нет. Если `.claude/settings.json` лежит
   внутри старого пути из аргументов, `plan_settings` начинает с «файла нет».
6. `uninstall.sh`: встроенный `python3` (скрипт проекта может быть старым) убирает
   записи хука, чья команда содержит `.claude/scripts/session-handoff.py`, пустые
   `SessionStart` и `hooks`; `autoCompactWindow` – при записи `installer-key` и
   значении 400 000. Неизмененный файл установщика удаляется целиком, как сейчас.
   Файл установщика, пустой после чистки, тоже удаляется. Список «Will be removed»
   называет чистку. Ссылка, не-JSON файл или нет `python3` – файл остается, вывод
   говорит убрать хук вручную. Чистка идет до цикла `rm -rf`, то есть до удаления
   манифеста: прерванный запуск повторяется с той же записью `installer-key`.
7. Тесты и документы.

### Files

Edit:
- `template/.claude/scripts/session-handoff.py`, `.claude/scripts/session-handoff.py` –
  вывод добавленных частей (две копии одинаковые)
- `scripts/install.sh` – `plan_settings`, обновление, `--take-over`, манифест новой
  установки
- `scripts/uninstall.sh` – чистка `.claude/settings.json`
- `scripts/tests/test_session_handoff.py` – вывод `--settings`
- `scripts/tests/install-update.sh` – обновление без хука, «Nothing to update»,
  манифест, `uninstall.sh` с дополненным файлом, своим порогом, без записи
- `scripts/tests/install-takeover.sh` – take-over добавляет хук, не JSON остается,
  `.claude/settings.json` внутри старого пути
- `scripts/tests/install-agent.sh` – строка `installer-key` новой установки, нет ее при
  своем пороге, нет строк скрипта в выводе
- `template/WORKFLOW.md` («Handoff after compaction»), `SETUP.md` – обновление,
  take-over, удаление

### Constraints

- Ключи проекта не меняются; `.claude/settings.local.json` не трогаем.
- Новая установка ведет себя как сейчас.
- `uninstall.sh` не делает коммит.
- `.context/blueprint.md` – курируемый файл: правка только в отчете как предложение.

### Verification

- `bash scripts/tests/install-update.sh`, `install-agent.sh`, `install-takeover.sh`,
  `install-docs.sh` проходят.
- `python3 scripts/tests/test_session_handoff.py` проходит.
- Тесты называют случаи:
  - обновление без других изменений и без хука делает коммит на ветке обновления;
  - повторное обновление пишет «Nothing to update» и не создает ветку;
  - обновление без изменений с не-JSON файлом пишет заметку `manual`;
  - `uninstall.sh` не трогает измененный проектом `autoCompactWindow`;
  - `uninstall.sh` убирает хук у проекта без записи `installer-key`, порог остается;
  - `uninstall.sh` чистит файл установки, дополненный проектом, ключи проекта
    остаются;
  - вывод `--settings` пуст при коде 1.
- Полный `RUNNER_CHECK` из `.claude/workflow.conf` проходит.

### Changes along the way

- Запись порога в манифесте: `installer-key autoCompactWindow .claude/settings.json`.
  Старый `uninstall.sh` пропускает строку с неизвестным видом.
- `uninstall.sh` удаляет файл установщика, если после чистки в нем нет ключей.
- Новая установка использует `plan_settings` и `apply_settings`, как обновление: одно
  правило строк манифеста для `.claude/settings.json`.
- `manifest_hash` получил второй аргумент – вид строки (`file` или `installer`).
- Тест `test_uninstall_knows_the_hook` сверяет путь скрипта и порог встроенного Python
  `uninstall.sh` с `session-handoff.py`.
- Обновление, у которого единственное изменение – хук в `.claude/settings.json`,
  а git игнорирует этот файл, пишет файл и «Nothing to update» без ветки: коммиту
  нечего взять (находка `/code-review`).
