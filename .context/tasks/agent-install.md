---
title: "Установка шаблона агентом по ссылке на GitHub"
status: in-progress
priority: 3
created: 2026-12-18
---

# Установка шаблона агентом по ссылке на GitHub

Владелец 2026-12-18: «довольно немного людей будут вручную ставить наш шаблон через
install.sh. а будут просто в директории, даже без .git запускать claude или в уже
существующем проекте запускать claude и просить поставить шаблон, давая ссылку на
github». Первый реальный случай – перевод `omle-platform` со старой версии (`v1`).

Сейчас агент с ссылкой не находит своего входа. `README.md` начинается со слоев и
шагов для человека, корневой `CLAUDE.md` – инструкция мейнтейнера. `install.sh`
задает около 10 вопросов в порядке, который зависит от профиля, требует `.git`,
перезаписывает `CLAUDE.md` существующего проекта и отказывает проекту со старым
workflow без манифеста.

## Три сценария

1. Пустой каталог, даже без `.git`.
2. Существующий проект без workflow: свой код, свой `CLAUDE.md`.
3. Проект со старым workflow без манифеста (`v1`, `v2`): `.claude/commands/`,
   `.claude/skills/meta/` или скиллы и `workflow.conf` старой версии.

## Что меняется

- **Вход для агента.** Файл `INSTALL.md` в корне на одну страницу. Первая строка
  `README.md`: агент, который ставит шаблон, читает только `INSTALL.md`. В файле: как
  узнать сценарий, что спросить у пользователя, одна команда установки, шаги после
  установки для каждого сценария.
- **Установка без вопросов.** `install.sh --yes` ставит шаблон без вопросов. Ответы
  приходят через переменные окружения, без переменной – значение по умолчанию:

  | Переменная | Вопрос | По умолчанию |
  | --- | --- | --- |
  | `WT_PROFILE` | профиль | `project` |
  | `WT_NAME` | имя проекта | имя каталога |
  | `WT_REMOTE` | адрес `origin` | без remote |
  | `WT_CODE_REPO`, `WT_UPSTREAM_REPO`, `WT_UPSTREAM_BRANCH` | devmeta | как в вопросах |
  | `WT_COMM_LANG`, `WT_CONTEXT_LANG`, `WT_CODE_LANG` | языки | `English` |
  | `WT_HIDE_FILES`, `WT_HIDE_COMMITS` | скрыть файлы, атрибуцию | `n` |
  | `WT_COMMIT` | первый коммит | `n` |
  | `WT_BRANCH_MODEL`, `WT_MERGE_MODE` | ветки, слияние | `trunk`, `local` |

  Неверное значение – ошибка с именем переменной, без изменений в каталоге.
- **Каталог без git.** С `--yes` установщик делает `git init` сам.
- **Существующий проект (сценарий 2).** Установщик не перезаписывает `CLAUDE.md` и
  файлы `.context/`, которые уже есть. Шаблонный `CLAUDE.md` с подставленными
  значениями ложится в `.claude/workflow-template/CLAUDE.md.installed`. Агент
  переносит нужное в `CLAUDE.md` проекта и показывает владельцу diff.
- **Переход со старого workflow (сценарий 3).** `install.sh --take-over [--yes]
  [<старый файл>...]`:
  - каждый файл шаблона, который уже есть в проекте, считается неизмененным и
    заменяется версией шаблона;
  - старые файлы из аргументов удаляются; файлы, которых нет ни в шаблоне, ни в
    аргументах, остаются – это собственные файлы проекта;
  - значения `workflow.conf` проекта остаются; новые ключи берутся из переменных
    `WT_*`, иначе по умолчанию;
  - пишется манифест; Git – как у `update`: чистое дерево, ветка
    `feature/workflow-update-<YYYY-MM-DD>`, один коммит; скрытый workflow – без
    коммита;
  - проект с манифестом `--take-over` не трогает и завершается с ошибкой: для него
    есть обычное обновление;
  - путь из аргументов вне проекта – ошибка, ничего не удаляется;
  - обычная установка на старом workflow по-прежнему отказывает и называет
    `--take-over`.

  `INSTALL.md` ведет агента: спросить ветки и режим слияния, не брать значения по
  умолчанию молча; спросить, какие старые скиллы – собственные скиллы проекта, и не
  передавать их в аргументах; перенести факты стенда в `.claude/stand.md`; перевести
  `decisions.md` в ADR, `to-do.md` – в карточки; сравнить `CLAUDE.md` с шаблонным.
- **Первая сессия.** Агент заполняет плейсхолдеры `CLAUDE.md` и
  `.context/blueprint.md` (`{COMPONENT_1}`, `{MAIN_FLOW}`) по коду проекта: стек,
  команды, компоненты, основной поток. Подсказка установщика и раздел «Initial setup»
  `template/WORKFLOW.md` называют оба файла. Для devmeta-профилей blueprint описывает
  код в `code/`. Пункт пришел из `first-session-blueprint`: в прогоне на `humanize`
  агент заполнил только `CLAUDE.md`, blueprint остался пустым каркасом. Карточку
  `first-session-blueprint` отклонить: «объединена с `agent-install`».
- `SETUP.md` описывает `--yes`, переменные и `--take-over`.

## Что остается

- Установка человеком через curl и вопросы работает как сейчас.
- `update` по манифесту работает как сейчас.
- Тесты `install-docs.sh`, `install-update.sh`, `workflow-done.sh` проходят. В
  `install-docs.sh` меняется один случай: существующий `CLAUDE.md` (ссылка) теперь
  остается, а не перезаписывается. Ответы интерактивной установки в тестах не
  меняются.

## Вне задачи

- Минимальный путь для человека в `README.md` – `easy-entry`.

## Plan

### Context

`scripts/install.sh` ставит шаблон по вопросам и обновляет проект с манифестом.
Агент с ссылкой на GitHub не имеет входа и не может ответить на вопросы. Задача
добавляет `INSTALL.md`, установку без вопросов, сохранение файлов существующего
проекта и переход со старого workflow.
Depends on: манифест установки и `update` в `install.sh`.

### What to implement

1. `install.sh`: разбор аргументов – `--yes`, `--take-over`, пути старых файлов
   (только с `--take-over`). Неизвестный флаг – ошибка.
2. `install.sh`, новая установка с `--yes`: значения из `WT_*` (таблица карточки),
   проверка всех значений до любых изменений, ошибка называет переменную.
   `WT_UPSTREAM_REPO` обязателен для `contribution`. Без вопроса «Continue?» и без
   вопроса о непустом каталоге. Без `.git` с `--yes` – `git init` после проверки
   значений; без `--yes` – ошибка, как сейчас.
3. `install.sh`, новая установка: `CLAUDE.md` и файлы `.context/`, которые уже есть,
   не заменяются (как `docs/`): копируются только отсутствующие файлы. Шаблонный
   `CLAUDE.md` с подставленными значениями всегда ложится в
   `.claude/workflow-template/CLAUDE.md.installed`. Итог установки говорит, что
   `CLAUDE.md` сохранен и где шаблонный. Предупреждение о непустом каталоге
   перечисляет новые правила. `.claude/settings.json` проекта не заменяется: с
   `WT_HIDE_COMMITS=y` установщик сообщает, какой ключ добавить.
4. `install.sh --take-over [--yes] [<старый файл>...]`:
   - есть манифест – ошибка, ничего не меняется; нет старого workflow
     – ошибка. Признак старого workflow: `.claude/workflow.conf`,
     `.claude/skills/meta/` или `.claude/index.md` (`v1`). Свои `.claude/skills/`
     проекта без этих файлов – сценарий 2;
   - каждый путь из аргументов существует и лежит внутри проекта, не `.git`, не
     корень и не содержит `.claude/workflow.conf`; иначе ошибка до изменений;
   - Git как у `update`: чистое дерево, ветка `feature/workflow-update-<дата>`
     для `project`, текущая ветка для devmeta, без коммита для скрытого workflow;
     занятая ветка – ошибка;
   - профиль, ветки, слияние, devmeta-адреса: значение `workflow.conf` проекта,
     иначе `WT_*`, иначе по умолчанию; имя и языки – `WT_*`, иначе по умолчанию.
     `prepare_template` подставляет эти значения в `workflow.conf` шаблона, поэтому
     общий код новых ключей берет значение по умолчанию из шаблона и не читает
     `WT_*`; `update` не меняется;
   - без `--yes` установщик спрашивает через `ask`: имя, три языка, каждый новый
     ключ `workflow.conf`; вопроса «Continue?» нет;
   - удаляются пути из аргументов; для скрытого workflow (без коммита) они сначала
     копируются в `.claude/workflow-template/taken-over/`; все файлы шаблона (`owned_files`) копируются с
     заменой; `CLAUDE.md`, `.context/`, `docs/` – только отсутствующие файлы;
   - `workflow.conf`: значения проекта остаются, новые ключи дописываются с
     комментарием: код выносится из `update_workflow` в функцию; без файла – заголовок шаблона и все
     ключи;
   - блок `.gitignore` – код `update_workflow` выносится в функцию;
   - прерванный запуск печатает команду отката, как `update`; команда очищает
     `.claude .context docs CLAUDE.md WORKFLOW.md`; пишутся манифест и
     `CLAUDE.md.installed`; один коммит `chore: take over workflow from template`;
   - обычная установка на старом workflow отказывает и называет `--take-over`;
     сообщение сохраняет фразу «without the install manifest» (`install-update.sh`
     ее проверяет) и больше не ссылается на `adopt-project`.
5. Подсказка установщика, раздел «Initial setup» `template/WORKFLOW.md`, `README.md`,
   `SETUP.md`: первая просьба называет `CLAUDE.md` и `.context/blueprint.md`; для
   devmeta blueprint описывает код в `code/`.
6. `INSTALL.md` в корне: как узнать сценарий, что спросить, одна команда, шаги после
   установки для трех сценариев и для уже установленного шаблона. Первая строка
   `README.md` отправляет агента в `INSTALL.md`.
7. `SETUP.md`: `--yes`, переменные `WT_*`, существующий проект, `--take-over`.
8. Карточка `first-session-blueprint`: `status: rejected`, `## Reason` «объединена с
   `agent-install`».
9. Тесты: `install-docs.sh` – случай `linked-claude` проверяет, что ссылка
   осталась; новый случай `.context/` проекта сохраняется. Новый тест
   `scripts/tests/install-agent.sh`: `--yes` без `.git`, переменные, неверное
   значение без изменений, `contribution` без upstream, `--take-over` (замена,
   удаление аргументов, собственные файлы остаются, ключи `workflow.conf`,
   манифест, ветка и один коммит, отказ с манифестом, путь вне проекта, отказ
   обычной установки с именем `--take-over`, `update` после `--take-over`).
   Еще случаи: неизвестный флаг, путь без `--take-over`, `--take-over` без
   `--yes` с ответами из stdin, проект со своими `.claude/skills/` ставится как
   сценарий 2, `settings.json` проекта сохраняется, команда `bash -s -- --yes` из
   `INSTALL.md`. Установщик в тесте работает без терминала (`setsid`) и с
   `</dev/null` при `--yes`. Тест добавляется в `RUNNER_CHECK`.

### Files

Create:

- `INSTALL.md`
- `scripts/tests/install-agent.sh`

Edit:

- `scripts/install.sh` – пункты 1–5
- `scripts/tests/install-docs.sh` – случай `linked-claude`, случай `.context/`
- `README.md` – первая строка, первая просьба
- `SETUP.md` – пункты 5, 7
- `template/WORKFLOW.md` – раздел «Initial setup»
- `.claude/workflow.conf` – `RUNNER_CHECK` с новым тестом
- `.context/tasks/first-session-blueprint.md` – отклонение

### Constraints

- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Интерактивная установка задает те же вопросы в том же порядке: ответы тестов не
  меняются.
- `update` по манифесту работает как сейчас.
- `template/` сохраняет плейсхолдеры.
- `.context/blueprint.md` (кураторский файл) не правится: правка раздела 2.3 – в
  отчет для `/sync`.

### Verification

- `bash scripts/tests/install-docs.sh`
- `bash scripts/tests/install-update.sh`
- `bash scripts/tests/workflow-done.sh`
- `bash scripts/tests/install-agent.sh`
- `python3 scripts/tests/test_runner.py`
- `bash -n scripts/install.sh`; `shellcheck`, если он есть

### Changes along the way

- `/check-plan`: признак старого workflow сужен до `workflow.conf`,
  `.claude/skills/meta/`, `.claude/index.md` – иначе проект со своими скиллами
  получал бы отказ.
- `/check-plan`: `.claude/settings.json` проекта не перезаписывается.
- `/check-plan`: откат прерванного `--take-over` и копия удаленных путей для
  скрытого workflow.
- `/code-review`: `--yes` не делает `git init` внутри другого репозитория и создает
  ветку `main` независимо от `init.defaultBranch`.
- `/code-review`: интерактивный `--take-over` спрашивает профиль, ветки, слияние и
  адреса devmeta до подготовки шаблона; `plan_conf_additions` не спрашивает их
  повторно.
- Последняя строка установки `[ -z "$REMOTE_URL" ] && echo` давала код выхода 1 при
  заданном remote; заменена на `if`.

## ADR candidates

- Установка для агента: `INSTALL.md` и `--yes` с переменными `WT_*` вместо вопросов;
  `install.sh` сохраняет `CLAUDE.md` проекта.
- Решение уточняет ADR `2026-06-20-install-gitignore-and-visibility`: `CLAUDE.md` и
  `.context/` проекта больше не перезаписываются.
