---
title: "Противоречия и многословие инструкций обоих слоев"
status: in-progress
priority: 1
created: 2027-01-01
---

# Противоречия и многословие инструкций обоих слоев

Аудит 2027-01-01: 4 свежих агента прочитали правила, скиллы, `CLAUDE.md`,
`WORKFLOW.md`, скрипты и установщик. Сессия проверила находки высокой важности по
файлам. Номера строк – слой `template/`; у агентов номера строк местами сдвинуты,
текст совпадает. Каждая правка идет в оба слоя, если файл есть в обоих.

## Решения владельца

- 2027-01-01: первый заход – находки 1–17, правка в обоих слоях, ручной путь
  `/lead`; карточка – первая в очереди. Находки 18–30 – следующие заходы.
- 2027-01-01: список скиллов с `disable-model-invocation` приведен к
  фронтматтеру (10 скиллов); флаг ни у одного скилла не снят.

Ветка задачи идет от `feature/simplicity-rule` (PR #90 не слит, правки ссылаются на
`simplicity.md`); после слияния PR #90 ветку перенести на `main`.

## Simplicity

1. **Case** – просьба владельца 2027-01-01: инструкции многословны и противоречат
   друг другу; аудит нашел 17 противоречий высокой важности.
2. **Minimum** – правка одной строки на каждое противоречие (находки 1–17); дубли
   заменить ссылкой на одно место.
3. **Cost** – правки текста в существующих файлах; новых команд, ключей и файлов нет.
4. **Cheaper** – нет: противоречие устраняет только правка текста.
5. **Known limit** – сокращение на 25–50% (находка 30) – отдельные карточки по
   решению владельца.
6. **Cause** – правила и скиллы писали по одному, каждый повторял соседние правила
   своими словами; копии разошлись.

### Changes along the way

- `/close`: ссылка на `WORKFLOW.md` «Attempt» убрана в обоих слоях. Тест `layers`
  требует одинаковый `/close`, а путь к файлу в слоях разный.
- Второе мнение нашло 7 мест: карточка без `## Simplicity` в `/go`, попытки
  `timeout` и `check-failed` без шагов, `/check-plan` в «Not run», механизм
  `/run-script`, порядок devmeta в `/roadmap`, оговорка в `/polish`, push в шаге 6
  `/lead`. Все 7 исправлены.

## Находки

### Высокая важность – две инструкции нельзя выполнить вместе

1. `technical-text-style.md` распространяется на тела коммитов и запрещает «причины
   решений»; `adr-discipline.md` и `/commit` требуют раздел `Why:`. → instructions-audit
2. `simplicity.md`: сигнал останавливает проектирование; `/go` «Decision rule»:
   «Do not stop». Сигналов простоты нет в жестких остановках `/go`. → instructions-audit
3. `/summary` шаг 3 без согласования правит `.claude/rules/*.md` и `blueprint.md`;
   `CLAUDE.md`: правила принадлежат шаблону, `update` их заменяет, правки проекта –
   в `project-workflow.md`; `artifacts.md`: `blueprint.md` – только после согласия.
   `/sync` тоже предлагает новые файлы правил. → instructions-audit
4. `skill-boundaries.md` называет 7 скиллов с `disable-model-invocation`, во
   фронтматтере их 10 (`architect`, `next`, `organize`). `WORKFLOW.md`: «the rest
   Claude may also start»; комментарий `LEAD` в `workflow.conf` описывает путь из
   скиллов, которые модель не запускает. → instructions-audit
5. `/go` велит коммитить код после каждого шага; `/code-review` в `/go` смотрит
   незакоммиченный diff, `/polish` без аргумента – только закоммиченный
   (`merge-base..HEAD`). Один из шагов всегда идет по пустому diff, runner
   засчитывает его по факту вызова. → instructions-audit
6. `/polish`: «Wait for per-item response»; `/go`: «No per-item confirmation».
   После загрузки скилла его текст свежее; в `claude -p` ожидание завершает прогон.
    → instructions-audit
7. `/lead` «attempt»: «Decide with the owner which of three paths»; «Run limits» и
   раздел пакета: повтор без нового «да», «Do not wait for the owner».
    → instructions-audit
8. `/close` для hotfix в модели `dev`: `git checkout dev && git rebase main`;
   `branching.md` запрещает переписывать историю вне ветки задачи. → instructions-audit
9. `runner.py --accept-only` не проверяет шаги `polish` и `code-review`; `/lead`
   предлагает так доставить попытку, в том числе `incomplete`, у которой шага нет.
    → instructions-audit
10. `/lead` после прогона велит «Finish the step first: `/code-review` by a fresh
    agent», но `/code-review` работает как fork и видит разговор; `finished` уже
    доказал оба вызова. → instructions-audit
11. `/lead` и `/go` пушат ветку задачи без условия на `MERGE_MODE`; `branching.md`
    для `local`: «Nothing is pushed». → instructions-audit
12. `/lead`: просить слияние только после зеленого пайплайна; в `local` пайплайна
    нет, слияние невозможно по тексту. → instructions-audit
13. `/close` просит «да» владельца на коммит правок без задачи и внутри `/go`;
    `/go`: «the owner waits for the finished result, not for questions».
    → instructions-audit
14. `/run-script` шаг 7 сам коммитит и пушит; у скилла нет
    `disable-model-invocation`; `skill-boundaries.md` запрещает коммит своей
    последовательностью команд, `branching.md` – коммит в `main` при `pr`.
    → instructions-audit
15. `/architect` создает карточку без `## Simplicity` и дальше строит план от этого
    раздела. → instructions-audit
16. `/roadmap`: правки карточек – на ветке интеграции; `branching.md` при `pr`
    запрещает коммит в `main`/`dev` и отправляет правки без задачи в ближайший PR.
    → instructions-audit
17. Корень: `CLAUDE.md` «Findings» требует `scripts/findings.sh` перед `/close`;
    `/close` скрипт не вызывает, `/go` в runner закрывает карточку без проверки.
    отклонено: карточки с находками закрывает сессия, которая видит правило
    `CLAUDE.md`; через runner такие карточки не идут (решение владельца
    2027-01-01).

### Средняя важность – расхождение копий и путаница

18. `artifacts.md` (шаблон): `WORKFLOW.md` – курируемый файл; `WORKFLOW.md` и
    `/organize`: файл заменяет `update`. → instructions-audit-rest
19. `artifacts.md`: сначала предложение, потом правка; `reporting.md`: «Claude makes
    the edit and shows it». → instructions-audit-rest
20. `skill-boundaries.md`: «`/dev` proposing a commit» запрещено, ниже разрешено
    предложение коммита; `/commit` «Intermediate commits» читается как общее
    поведение. → instructions-audit-rest
21. `template/.claude/skills/close/SKILL.md` ссылается на `template/WORKFLOW.md` –
    в развернутом проекте такого пути нет. → instructions-audit-rest
22. Локальное слияние описано дважды и по-разному: `next` runner (`merge --ff-only`
    без rebase, попытки остаются) и `/close` шаги 4–5; в пакете `git branch -d`
    после rebase отказывает. → instructions-audit-rest
23. `/go`: «Решил без вас» и «Decided without you»; `/lead` ищет английские имена
    разделов, отчет пишется на языке общения. → instructions-audit-rest
24. `/next` ждет колонку milestone от `workflow.sh tasks`, ее печатает только
    `roadmap`. → instructions-audit-rest
25. `/task` не пишет `priority` и `created`; `/retro` считает по `created`.
    → instructions-audit-rest
26. `waits` для «нет случая» (`simplicity.md`, `/roadmap`) против определения
    «внешнее событие» в `artifacts.md`; значение не задано. → instructions-audit-rest
27. `scripts/findings.sh` считает отметкой любую стрелку; память сессии разрешает
    статус «ждет решения владельца», которого нет в `CLAUDE.md` и скрипте.
    → instructions-audit-rest
28. `uninstall.sh` удаляет `CLAUDE.md` и `.context/`, даже если они были в проекте
    до установки; `SETUP.md` обещает их сохранить. → instructions-audit-rest
29. Мелкое: `/writing-style` смягчает запрет длинного тире; корневой `CLAUDE.md`:
    `/architect` «no edits»; `CONTRIBUTION.md` – устаревшая копия `CLAUDE.md` без
    `/lead`; hotfix-карточка при `pr` не удаляется; `artifacts.md` ссылается на
    `## Milestones` без «if present»; `WORKFLOW.md` просит заполнить плейсхолдеры,
    которые заполняет установщик. → instructions-audit-rest

### Многословие и дубли

30. Оценка агентов, слов можно убрать без изменения поведения: правила и
    `CLAUDE.md` – ~1 100 из ~4 400 (25%); цепочка `lead`–`close` – ~3 200 из ~9 900
    (`lead` 4 150 → ~2 000: пакет, приемка и инцидент – в отдельные файлы);
    остальные скиллы – ~2 750 из ~8 700 (`run-script`, `rehearsal`, `roadmap`
    повторяют skeleton и правила). Повторы одного правила: второе мнение – 5 мест,
    наблюдатель и `finish-merge` – 4, `LEAD=auto` – 5, «ADR пишет только владелец»
    – 6. `/next` можно влить в `/architect`.
    → instructions-audit-rest
