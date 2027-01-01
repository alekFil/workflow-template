---
title: "Старые находки повторного аудита инструкций"
status: next
priority: 2
created: 2027-01-01
---

# Старые находки повторного аудита инструкций

Повторный аудит 2027-01-01 (`reaudit-findings`) нашел пункты, которые были в тексте
до пакета аудита. PR #91 их не исправлял. Номера пунктов – из `reaudit-findings`.
Правка идет в оба слоя, если файл есть в обоих.

## Simplicity

1. **Case** – повторный аудит 2027-01-01 по просьбе владельца: 34 старых пункта.
2. **Minimum** – правка одной строки на пункт; дубли заменить ссылкой.
3. **Cost** – правки текста в существующих файлах.
4. **Cheaper** – нет.
5. **Known limit** – аудитор – тоже модель, прогон не полный.
6. **Cause** – первый аудит эти места пропустил.

## Находки

- 1.3 high, old: `/commit` шаг 3 берет для ветки без задачи slug текущей карточки;
  по `artifacts.md` такая ветка делает карточку текущей, `/close` удалит чужую
  карточку.
  → reaudit-old-findings
- 1.5 medium, old: `lead`: проверка меняется только через ADR; при
  `DECISIONS_DIR=none` ее нельзя изменить никогда; `WORKFLOW.md`: «Only you
  decide».
  → reaudit-old-findings
- 1.6 medium, old: `adr-discipline.md`: причина всегда в `Why:`; `/commit` и
  `/summary`: только когда причина неочевидна.
  → reaudit-old-findings
- 1.7 medium, old: `CLAUDE.md` называет `WORKFLOW.md` справкой владельца, а `/lead`
  берет из него описание runner; `rate_limit` нет в списке полей результата
  `WORKFLOW.md`.
  → reaudit-old-findings
- 1.12 low, old: `text-conventions.md`: «единственное место с длинным тире» неверно
  для проекта с данными.
  → reaudit-old-findings
- 1.14 low, old: список начала сессии повторен в `WORKFLOW.md` с `docs/product.md`
  вместо `PRODUCT_FILE`; «Typical workday» повторяет таблицу команд.
  → reaudit-old-findings
- 1.15 low, old: `WORKFLOW.md` «Typical workday»: `/polish` после `/commit`, а
  подпись – «перед коммитом».
  → reaudit-old-findings
- 4.3 medium, old: корневой `/summary` без согласования правит `.claude/rules/*.md`
  одного слоя; `CLAUDE.md` требует переносить правку в другой слой.
  → reaudit-old-findings
- 4.6 low, old: `findings.sh` принимает `## Findings` и `rejected:`, `CLAUDE.md`
  их не называет.
  → reaudit-old-findings
- 4.7 low, old: `/organize` не упоминает находки и `findings.sh`.
  → reaudit-old-findings
- 4.8 low, old: `CLAUDE.md` «Components»: у `scripts/` нет `findings.sh` и
  `tests/`, в «Top-level» нет `INSTALL.md`.
  → reaudit-old-findings
- 4.9 low, old: `README.md:72`: «one SKILL.md per command», а в каталогах скиллов
  есть и другие файлы (`lead/*.md` – new).
  → reaudit-old-findings
- 4.10 low, old: `README.md:153-155` называет только скиллы, которые меняют git, без
  `/architect` и `/organize`.
  → reaudit-old-findings
- 4.11 low, old: `CONTRIBUTION.md:13-16` повторяет описание слоев из `CLAUDE.md`.
  → reaudit-old-findings
- 4.12 low, old: `WORKFLOW.md:651`: «docs/product.md» вместо `PRODUCT_FILE`
  (совпадает с 1.14).
  → reaudit-old-findings
- 3.2 high, old: `/report` берет «последние 10 строк» `workflow.sh done`, а `done`
  печатает от новых к старым: в отчет попадают самые старые задачи.
  → reaudit-old-findings
- 3.6 medium, old: `skeleton/run/checks/README.md` и `10_example.sh` – формат
  `ADR-NNN`; в шаблонном `adr-discipline.md` ID – `YYYY-MM-DD-<slug>`.
  → reaudit-old-findings
- 3.7 medium, old: `/organize` правит `CLAUDE.md` без согласования; `artifacts.md` и
  `reporting.md` требуют «да».
  → reaudit-old-findings
- 3.8 medium, old: `/retro` ищет раздел «Действия», а отчет пишется на языке общения.
  → reaudit-old-findings
- 3.9 medium, old: `/retro` в devmeta считает карточки в репозитории кода.
  → reaudit-old-findings
- 3.10 medium, old: `/summary` шаг 1 «a task branch is open» читается как «есть любая
  ветка задачи»; при `pr` такие ветки есть почти всегда.
  → reaudit-old-findings
- 3.13 low, old: путь теста в `skeleton/run/checks/README.md` не совпадает с
  указанием `/run-script` «test directory of the project».
  → reaudit-old-findings
- 3.14 low, old: `/roadmap`: «Queue updated → .context/tasks/» вместо `TASKS_DIR`.
  → reaudit-old-findings
- 3.17 low, old: `skeleton/run/run_linux.sh`: «task branch … or dev after it» –
  модель `dev`; в trunk это `main`.
  → reaudit-old-findings
- 3.18 low, old: `/retro` читает только `check-task-after.log`, runner пишет и
  `check-project-after.log`.
  → reaudit-old-findings
- 2.4 medium, old (перенесено): `batch.md`: «`next` of the result is `null`» с
  `--no-pr`; при `local` runner печатает команду слияния, пакет может слить задачу
  в цель посреди очереди.
  → reaudit-old-findings
- 2.5 medium, old: при `local` команда `next` не удаляет ветки попыток
  (`runner-next-local`).
  → reaudit-old-findings
- 2.7 low-medium, old: `watch-merge` выходит и с `NEW`, `/close` и `/lead` называют
  только `MERGED` и `CLOSED`.
  → reaudit-old-findings
- 2.8 low-medium, old (перенесено): название PR ветки пакета – тема самого старого
  коммита, то есть «docs: card <slug>».
  → reaudit-old-findings
- 2.9 low-medium, old: `/lead`: «name the status, the `reason` and the options» при
  провале; `reporting.md` требует каждую упавшую строку лога.
  → reaudit-old-findings
- 2.12 low, old: `/lead` «Handoff»: первая строка – язык, а `session-handoff.py` уже
  печатает строку языка.
  → reaudit-old-findings
- 2.13 low, old: `/polish`: список правил процесса для пропуска неполон
  (`profiles.md`, `simplicity.md`, `technical-text-style.md`).
  → reaudit-old-findings
- 2.14 low, old: `/check-plan`: «edited plan is committed with the plan» – не
  сказано, кто коммитит вне `/go`.
  → reaudit-old-findings
- 7.1 medium, old: push `/run-script` при `local` против «Nothing is pushed» в
  `branching.md`; после rebase в `/close` ветку на `origin` нельзя обновить и никто
  ее не удаляет. Так было и на `main` до пакета.
  → reaudit-old-findings
