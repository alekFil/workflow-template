---
title: "Повтор с попытки закрытой задачи дает второй Closes-Task"
status: in-progress
priority: 10
created: 2026-12-22
milestone: factory-project
---

# Повтор с попытки закрытой задачи дает второй Closes-Task

Находка пакета 2026-12-22, задача `install-takeover-gaps`. Прогон 1 закрыл задачу в
песочнице (`/close`), но кончился `check-failed`. Попытка
`attempt/install-takeover-gaps-1` унесла коммит закрытия. Повтор с
`--base attempt/...` вернул карточку первым коммитом и закрыл задачу второй раз. В
`main` два коммита `Closes-Task: install-takeover-gaps` (`03a2398`, `e5bd0bc`), и
`workflow.sh done` показывает задачу дважды. `/retro` и `/report` считают такую
задачу два раза.

## Решения

- 2026-12-22, лидер по рекомендации, владелец подтверждает в «да» на прогон:
  исправляем вывод `workflow.sh done`, Runner не меняем. Исправление вывода
  убирает и дубль, который уже есть в истории `main`.
- 2026-12-22, там же: задача показана один раз, в строке самого нового коммита
  закрытия.

## Что изменить

- `workflow.sh done` выводит каждый slug один раз. Если slug стоит в нескольких
  коммитах, его показывает самый новый коммит. Более старые коммиты этот slug не
  показывают.
- Коммит, который закрыл несколько задач, остается в выводе с теми slug, которые
  в нем остались. Его `Milestone` не меняется.
- Коммит, у которого не осталось ни одного slug, в вывод не попадает.
- Изменение есть в обоих слоях: `.claude/scripts/workflow.sh` и
  `template/.claude/scripts/workflow.sh`. Сейчас эти файлы одинаковые и остаются
  одинаковыми.
- Тест `scripts/tests/workflow-done.sh` проверяет новое поведение.

## Что остается

- Формат строки: `<hash> <date> <slug,slug> <milestones>`, порядок строк – от
  нового к старому.
- Все случаи, которые сейчас проверяет `scripts/tests/workflow-done.sh`: строки
  `Closes-Task:` в любом абзаце, CRLF, пробелы вокруг значения, отказ от строк с
  отступом, от упоминаний в тексте, от `<slug>` и от другого регистра.
- Пустая история: вывод пустой, код выхода 0.
- Остальные команды `workflow.sh` и проверка проекта (`RUNNER_CHECK`).

## Вне задачи

- Runner и `/close`: повтор с попытки по-прежнему может создать второй коммит
  закрытия.
- Переписывание истории `main`.

## Оценка

- Частей: 1.
- Время Runner: около 20 минут.
- Слияний у владельца: 1.

## Plan

### Context
`workflow.sh done` читает историю `git log` от нового коммита к старому. Каждый
коммит с строкой `Closes-Task:` дает одну строку вывода. Повтор закрытия дает два
коммита с одним slug, и задача попадает в вывод дважды.
Depends on: –
Data volume: вся история `git log`, один проход awk; память – множество slug.

### What to implement
1. В awk функции `done_tasks` добавить массив `seen`. Slug, который уже есть в
   `seen`, не добавляется в строку коммита. Новый slug попадает в `seen`. Порядок
   `git log` от нового к старому, поэтому slug остается в самом новом коммите.
   Комментарий над awk и строка usage (`workflow.sh:8`) говорят: каждый slug один
   раз, в самом новом коммите закрытия.
2. Коммит без оставшихся slug не печатается: это уже делает `flush()` при пустом
   `slugs`. `Milestone` коммита не меняется.
3. Скопировать `.claude/scripts/workflow.sh` в `template/.claude/scripts/workflow.sh`.
4. В `scripts/tests/workflow-done.sh` добавить коммиты, от старого к новому:
   `pi` с `Milestone: mvp`; `rho,sigma` с `Milestone: v2`; повтор `pi` с
   `Milestone: mvp`; повтор `sigma` без `Milestone`. Ожидаемый вывод: `pi` и
   `sigma` в повторах; общий коммит с `rho` и `v2`; первого коммита `pi` в выводе
   нет. Новые строки ожидаемого вывода стоят выше строки `spacing`:
   `row "$H_sigma2" sigma`, `row "$H_pi2" pi mvp`, `row "$H_rhosigma" rho v2`.
   Комментарий в заголовке теста называет случай повтора закрытия.

### Files
Edit:
- `.claude/scripts/workflow.sh` – `done_tasks`: массив `seen`, комментарий.
- `template/.claude/scripts/workflow.sh` – та же правка, файлы одинаковые.
- `scripts/tests/workflow-done.sh` – случаи повтора и описание в заголовке.

### Constraints
- Формат строки и порядок строк не меняются.
- Runner, `/close` и история `main` не меняются.

### Verification
- `bash scripts/tests/workflow-done.sh` выводит `workflow-done: OK`.
- `cmp .claude/scripts/workflow.sh template/.claude/scripts/workflow.sh` – код 0.
- Проверка проекта `RUNNER_CHECK` из `.claude/workflow.conf` проходит.
- `bash .claude/scripts/workflow.sh done | awk '{print $3}' | tr , '\n' | sort | uniq -d`
  в этом репозитории – пустой вывод.

### Changes along the way
- /check-plan: в шаги 1 и 4 добавлены комментарии и точные строки ожидаемого
  вывода – находки рецензента.

## Находки

- code-review: повтор закрытия без `Milestone:` скрывает milestone первого
  закрытия. отклонено: решение карточки, строку показывает самый новый коммит, и
  его `Milestone` не меняется.
- code-review: новая карточка с slug закрытой задачи скрывает раннее закрытие из
  `workflow.sh done`. → done-slug-reuse
