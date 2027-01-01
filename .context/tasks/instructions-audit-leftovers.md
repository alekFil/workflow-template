---
title: "Аудит инструкций: находки, которые не попали в первые карточки"
status: next
priority: 3
created: 2027-01-01
depends: instructions-audit-rest
---

# Аудит инструкций: находки, которые не попали в первые карточки

Аудит 2027-01-01: при сведении 4 отчетов агентов в `instructions-audit` часть
находок средней и низкой важности не была записана. Владелец спросил «все
сделали?», сверка отчетов с карточками нашла пропуск. Находки ниже проверены по
файлам 2027-01-01: текст на месте. Правка идет в оба слоя, если файл есть в обоих.

## Simplicity

1. **Case** – аудит 2027-01-01, сверка по вопросу владельца: 21 незаписанная
   находка.
2. **Minimum** – правка одной строки на находку 1–14; находки 15–21 – в карточки
   сокращения.
3. **Cost** – правки текста в существующих файлах.
4. **Cheaper** – нет.
5. **Known limit** – многословие решают карточки `shorten-*`. `findings.sh` не
   сравнивает число пунктов отчета и карточки: сверка по новой строке «Findings»
   ручная. Образец карточки в `artifacts.md` не менялся: разделы названы строкой
   списка.
6. **Cause** – сведение отчетов в карточку шло по памяти, без сверки пунктов.

## Находки

1. `profiles.md`: «its rules win over this workflow» не говорит, над какими
   правилами (стиль коммитов, `## Simplicity`, длина строки); `CLAUDE.md` не
   говорит, что `project-workflow.md` сильнее правила шаблона.
   → instructions-audit-leftovers
2. `CLAUDE.md` обоих слоев, «Navigation»: текущая задача – «card named after the
   branch»; `artifacts.md` учитывает поле `branch:` и карточку `in-progress` на
   `main`. Нужна ссылка на `artifacts.md`. «Да» владельца на правку корневого
   `CLAUDE.md` – 2027-01-01. → instructions-audit-leftovers
3. `artifacts.md`: образец карточки и список полей не называют `## Simplicity`
   (`simplicity.md`) и `## ADR candidates` (`adr-discipline.md`).
   → instructions-audit-leftovers
4. `WORKFLOW.md`: «pull request» и «merge request» для одного понятия.
   → instructions-audit-leftovers
5. `/lead` «Handoff»: триггер «After `/close` of a task»; на пути runner `/close`
   делает песочница, у лидера триггера нет. → instructions-audit-leftovers
6. `/lead`: «send the owner a notification» не называет способ; указатель на
   «After `check-failed`» стоит в шаге 5 до прогона; шаг 2 отсылает к шагу 1.
   → instructions-audit-leftovers
7. `/go`, «--runner»: «it pushes it and opens the pull request» – с `local` runner
   ничего не отправляет. → instructions-audit-leftovers
8. `/summary`: «task card statuses» – не сказано, удаляет ли он карточки готовых
   задач с трейлером `Closes-Task`. → instructions-audit-leftovers
9. `/rehearsal`: состояние production берется из `.claude/stand.md` (шаг 1) и из
   runbook и памяти (шаг 1, ниже); `run/stand/prod.sh` и `stand.md` хранят одно
   состояние дважды. → instructions-audit-leftovers
10. Отказ от карточки описан в `/task`, `/roadmap` («with the date») и
    `artifacts.md` по-разному. → instructions-audit-leftovers
11. Корень: `/retro` считает коммиты в `WORKFLOW.md`, а в корне этого файла нет.
    → instructions-audit-leftovers
12. Корень: комментарии `DECISIONS_DIR` и `PRODUCT_FILE` в `.claude/workflow.conf`
    старее шаблонных (нет `WT_DECISIONS_DIR`, `WT_PRODUCT_FILE`).
    → instructions-audit-leftovers
13. `README.md` «What you get»: в дереве нет `.claude/runner/`,
    `session-handoff.py`, `.claude/settings.json`; `docs/decisions/` без
    оговорки про `DECISIONS_DIR`. → instructions-audit-leftovers
14. `SETUP.md` «Update»: «Since this version» – без номера версии.
    → instructions-audit-leftovers
15. `/close`: аргумент `--force` «accepted and changes nothing» – 30 слов о пустом
    аргументе. → shorten-lead
16. Дубли цепочки: кандидаты в ADR в отчет – `/go` и `/close`; «write tests» –
    `/go` и `/dev`; «every 15 seconds» – `WORKFLOW.md` и `/close`. → shorten-lead
17. `/commit`: абзац о карточке, удаленной вне `/close`, стоит в шаге 2, его место
    – шаг 5 с трейлерами. → shorten-lead
18. `/polish`: ограничения повторяют алгоритм (~150 слов); `/check-plan` «Why a
    fresh agent» (~60 слов). → shorten-lead
19. «Карточка похожа на готовую» определяют 3 скилла: `/report`, `/sync`,
    `/roadmap`. → shorten-stand-skills
20. `run-script` и `rehearsal` повторяют skeleton и друг друга; «Windows
    specifics» (~200 слов) – редкий случай. → shorten-stand-skills
21. `/architect` дважды говорит про объем данных; `/record` и `/summary`
    пересказывают правила. → shorten-stand-skills
