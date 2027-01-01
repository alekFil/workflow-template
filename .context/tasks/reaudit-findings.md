---
title: "Повторный аудит инструкций на ветке PR #91"
status: in-progress
priority: 1
created: 2027-01-01
---

# Повторный аудит инструкций на ветке PR #91

Повторный аудит 2027-01-01 по просьбе владельца: 4 агента прочитали итоговое
состояние ветки `feature/instructions-audit-batch` (61ec252) без выводов первого
аудита. Каждый пункт отчета перенесен отдельно, номер – «отчет.пункт». Пометка
«new» – текст появился на ветке, «old» – был раньше. Находки «new» исправляются в
PR #91.

## Simplicity

1. **Case** – просьба владельца 2027-01-01: проверить, что пакет аудита не внес
   новых проблем.
2. **Minimum** – исправить находки «new» в PR #91; находки «old» – по решению
   владельца.
3. **Cost** – правки текста в существующих файлах.
4. **Cheaper** – нет.
5. **Known limit** – аудитор – тоже модель, прогон не полный.
6. **Cause** – правки 6 задач вносили разные исполнители, весь корпус после них
   никто не читал.

## Находки

Отчет 1 – правила, которые загружаются всегда (15 пунктов).

- 1.1 high, new: `technical-text-style.md:81` запрещает «причины решений», а
  карточки требуют их: `## Reason` с датой и причиной (`artifacts.md`), «Cause» и
  выбор с датой (`simplicity.md`), решения с датой (`lead` шаг 2).
  → reaudit-findings
- 1.2 high, new: `summary` и `sync`: «`update` replaces those files (`CLAUDE.md`)»
  читается как «update заменяет CLAUDE.md»; `WORKFLOW.md` и `CLAUDE.md` говорят,
  что `CLAUDE.md` остается.
  → reaudit-findings
- 1.3 high, old: `/commit` шаг 3 берет для ветки без задачи slug текущей карточки;
  по `artifacts.md` такая ветка делает карточку текущей, `/close` удалит чужую
  карточку.
  → reaudit-old-findings
- 1.4 medium, new: `lead` шаг 9 отправляет правки без задачи в push проверок, а
  `batch.md` велит им ждать ветки пакета.
  → reaudit-findings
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
- 1.8 medium, new (batch.md) / old: `waits` без `blocks` в `lead`, `batch.md`,
  `WORKFLOW.md`, а `artifacts.md` требует их вместе.
  → reaudit-findings
- 1.9 low, new: формат скрипта приемки описан в `lead`, `WORKFLOW.md` и
  `artifacts.md`.
  → reaudit-findings
- 1.10 low, new: «да» перед правкой курируемого файла – в 4 местах (`artifacts.md`
  дважды, `reporting.md`, `roadmap`).
  → reaudit-findings
- 1.11 low, new: `lead` шаг 2: «ask the owner in step 1» внутри шага 2.
  → reaudit-findings
- 1.12 low, old: `text-conventions.md`: «единственное место с длинным тире» неверно
  для проекта с данными.
  → reaudit-old-findings
- 1.13 low, new: `WORKFLOW.md`: «→ workflow.sh roadmap» без пути и без `/roadmap`.
  → reaudit-findings
- 1.14 low, old: список начала сессии повторен в `WORKFLOW.md` с `docs/product.md`
  вместо `PRODUCT_FILE`; «Typical workday» повторяет таблицу команд.
  → reaudit-old-findings
- 1.15 low, old: `WORKFLOW.md` «Typical workday»: `/polish` после `/commit`, а
  подпись – «перед коммитом».
  → reaudit-old-findings

Отчет 4 – расхождение слоев, установщик, тесты (12 пунктов).

- 4.1 high, old: корневой `/close` не запускает `scripts/findings.sh`, а `CLAUDE.md`
  «Findings» требует; `/go`, `next N`, `/summary`, runner закрывают по файлу
  скилла. Та же находка 17 первого аудита, владелец отклонил ее 2027-01-01.
  отклонено: 2027-01-01 владелец оставил ее отклоненной; шаблон строится заново,
  проверка находок там будет кодом.
- 4.2 medium, new: `scripts/findings.sh` считает отметкой стрелку в любом месте
  текста, не проверяет, что карточка `→ <slug>` существует, и пропускает раздел с
  другим заголовком, например `## Находки аудита`.
  → reaudit-findings
- 4.3 medium, old: корневой `/summary` без согласования правит `.claude/rules/*.md`
  одного слоя; `CLAUDE.md` требует переносить правку в другой слой.
  → reaudit-old-findings
- 4.4 medium, new: `README.md:165` после `/architect <topic>` пишет «Claude suggests
  the next card» – это делал удаленный `/next`.
  → reaudit-findings
- 4.5 low, new: `CLAUDE.md` велит сравнить число пунктов отчета и карточки, а
  `findings.sh` печатает только число неотмеченных.
  → reaudit-findings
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

Отчет 3 – остальные скиллы и skeleton (18 пунктов).

- 3.1 high, new: `/run-script` шаг 7 пушит только при `MERGE_MODE=pr`, а preflight
  skeleton (`base.sh`, `run_linux.sh`) всегда сверяет ветку с `origin`: при `local`
  запуск владельца останавливается или идет по старому скрипту.
  → reaudit-findings
- 3.2 high, old: `/report` берет «последние 10 строк» `workflow.sh done`, а `done`
  печатает от новых к старым: в отчет попадают самые старые задачи.
  → reaudit-old-findings
- 3.3 medium, new: `/run-script` шаг 7 пушит сам; `skill-boundaries.md` запрещает
  push своей последовательностью команд, скилла-владельца у этого push нет.
  → reaudit-findings
- 3.4 medium, new: `/architect` создает карточку по шагу 4 `/task` и пропускает шаг 1
  (проверка открытых и отклоненных) и шаг 3 (приоритет).
  → reaudit-findings
- 3.5 medium, new: `/roadmap` на ветке задачи при `local` показывает только карту,
  а при `pr` правит много карточек в PR чужой задачи, вопреки своей же причине.
  → reaudit-findings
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
- 3.11 low, new: `sync` и `summary`: «`update` replaces them (`CLAUDE.md`)» –
  совпадает с 1.2.
  → reaudit-findings
- 3.12 low, new (summary) / old: кто удаляет готовые карточки – `artifacts.md`
  называет только `/close`, а `/roadmap` «Done» тоже удаляет.
  → reaudit-findings
- 3.13 low, old: путь теста в `skeleton/run/checks/README.md` не совпадает с
  указанием `/run-script` «test directory of the project».
  → reaudit-old-findings
- 3.14 low, old: `/roadmap`: «Queue updated → .context/tasks/» вместо `TASKS_DIR`.
  → reaudit-old-findings
- 3.15 low, new (часть) / old: `/rehearsal` повторяет `run/checks/README.md`.
  → reaudit-findings
- 3.16 low, new: `/run-script`: шаг 2 отсылает к шагу 6, а шаг 6 – только указатель
  на `windows.md`: два перехода.
  → reaudit-findings
- 3.17 low, old: `skeleton/run/run_linux.sh`: «task branch … or dev after it» –
  модель `dev`; в trunk это `main`.
  → reaudit-old-findings
- 3.18 low, old: `/retro` читает только `check-task-after.log`, runner пишет и
  `check-project-after.log`.
  → reaudit-old-findings

Отчет 2 – цепочка поставки (16 пунктов).

- 2.1 high, new (lead) / old (WORKFLOW): после `incomplete` `/lead` запрещает
  доставку попытки без вызовов шагов, а `WORKFLOW.md` велит доставить
  `--accept-only` и доделать шаг на ветке; простой `--accept-only` для `incomplete`
  в `/lead` не закрыт.
  → reaudit-findings
- 2.2 medium, new (go) / old (lead): `/lead` ищет разделы «Not run» и «what remains
  for the owner», а в отчете `/go` это не названия разделов.
  → reaudit-findings
- 2.3 medium, new: `/lead` шаг 4 «as `/check-plan` step 2 does» – шаг 2 дает
  проверяющему `PRODUCT_FILE`, ADR и `### Files`, а `/lead` хочет «card only».
  → reaudit-findings
- 2.4 medium, old (перенесено): `batch.md`: «`next` of the result is `null`» с
  `--no-pr`; при `local` runner печатает команду слияния, пакет может слить задачу
  в цель посреди очереди.
  → reaudit-old-findings
- 2.5 medium, old: при `local` команда `next` не удаляет ветки попыток
  (`runner-next-local`).
  → reaudit-old-findings
- 2.6 medium, new: `/lead`: «a missing `/check-plan` needs a new run» – не сказано,
  считается ли прогон повтором по «Run limits» или нужно «да».
  → reaudit-findings
- 2.7 low-medium, old: `watch-merge` выходит и с `NEW`, `/close` и `/lead` называют
  только `MERGED` и `CLOSED`.
  → reaudit-old-findings
- 2.8 low-medium, old (перенесено): название PR ветки пакета – тема самого старого
  коммита, то есть «docs: card <slug>».
  → reaudit-old-findings
- 2.9 low-medium, old: `/lead`: «name the status, the `reason` and the options» при
  провале; `reporting.md` требует каждую упавшую строку лога.
  → reaudit-old-findings
- 2.10 low, new: hotfix при `pr`: коммит удаления карточки в PR к `dev` – не
  сказано про трейлер `Closes-Task`.
  → reaudit-findings
- 2.11 low, new: `/lead` шаг 10: наблюдатель «of `/close` step 6 for the branch» без
  цели; при `--base` цель PR – база.
  → reaudit-findings
- 2.12 low, old: `/lead` «Handoff»: первая строка – язык, а `session-handoff.py` уже
  печатает строку языка.
  → reaudit-old-findings
- 2.13 low, old: `/polish`: список правил процесса для пропуска неполон
  (`profiles.md`, `simplicity.md`, `technical-text-style.md`).
  → reaudit-old-findings
- 2.14 low, old: `/check-plan`: «edited plan is committed with the plan» – не
  сказано, кто коммитит вне `/go`.
  → reaudit-old-findings
- 2.15 low, new: `/lead` шаг 8: фраза про `incomplete` стоит в разборе прогона
  `finished`, где такого не бывает.
  → reaudit-findings
- 2.16 low, new: повторы внутри `/lead` и `/polish`: повтор с `--base`, «Run limits»
  в 3 местах, нестабильные тесты, режим `/polish` из `/go`.
  → reaudit-findings

Отчет исполнителя исправлений (1 пункт).

- 5.1 medium, new: `/go` шаг 1 создает карточку по шагу 4 `/task` и пропускает
  шаги 1 и 3 – та же проблема, что 3.4.
  → reaudit-findings

Отчет второго мнения по исправлениям (7 пунктов).

- 6.1 medium, new: `/roadmap` теперь запрещает правки на ветке задачи и при `pr`, а
  `branching.md` «No direct commits in `pr`» отправляет карточки в PR ветки задачи;
  исправление 3.5 перенесло проблему.
  → reaudit-findings
- 6.2 medium, new: push `/run-script` при `local`: после rebase в `/close` следующий
  push – не fast-forward, force-push при `local` запрещен, ветку на `origin` никто
  не удаляет; не сказано, что делать при «нет» владельца.
  → reaudit-findings
- 6.3 low, new: исключение `/run-script` в `skill-boundaries.md` разрешает push без
  условий, а скилл при `local` требует «да».
  → reaudit-findings
- 6.4 low, new: `/go` шаг 1 выполняет шаги 1–4 `/task`, а шаг 1 `/task` при
  отклоненной карточке спрашивает владельца; `/go` вопросов не задает.
  → reaudit-findings
- 6.5 low, new: `artifacts.md` и `reporting.md` потеряли требование «да» на
  показанный текст курируемого файла.
  → reaudit-findings
- 6.6 low, new: `blocks:` без значения в `lead` и `batch.md`; `artifacts.md` требует
  значение.
  → reaudit-findings
- 6.7 low, new: `/lead`: не сказано, считается ли прогон агента после `incomplete`
  повтором по «Run limits».
  → reaudit-findings

Отчет узкой проверки правок 6.1–6.7 (4 пункта).

- 7.1 medium, old: push `/run-script` при `local` против «Nothing is pushed» в
  `branching.md`; после rebase в `/close` ветку на `origin` нельзя обновить и никто
  ее не удаляет. Так было и на `main` до пакета.
  → reaudit-old-findings
- 7.2 low, new: «Hard stops» `/go` не называют отклоненную карточку; стоп-сигнал
  `/task` шага 4 внутри `/go` – вопрос владельцу. → reaudit-findings
- 7.3 low, new: «Run limits» определяют повтор только для дефекта кода, а повтор
  после `incomplete` и пропущенного шага считается повтором. → reaudit-findings
- 7.4 low, new: причина в `/roadmap` «a task branch touches only its own card» не
  держится ни одним правилом. → reaudit-findings
