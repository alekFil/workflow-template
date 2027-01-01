---
title: "Инструкции обоих слоев: путаница, дубли, многословие"
status: in-progress
priority: 2
created: 2027-01-01
depends: instructions-audit
---

# Инструкции обоих слоев: путаница, дубли, многословие

Находки 18–30 аудита 2027-01-01 (`instructions-audit`). Их первый заход не
исправлял: это не прямые противоречия, а расхождение копий, путаница и многословие.
Номера находок сохранены. Правка идет в оба слоя, если файл есть в обоих.
Сокращение текста делится на карточки по частям: правила и `CLAUDE.md`, `lead`,
`run-script`/`rehearsal`/`roadmap`.

## Решения владельца

- 2027-01-01: вторая часть аудита – находки 18–29, ручной путь `/lead`; ветка
  `feature/instructions-audit-rest` идет от `feature/instructions-audit`.
  Находка 30 – карточки `shorten-rules`, `shorten-lead`, `shorten-stand-skills`.

## Simplicity

1. **Case** – аудит 2027-01-01 по просьбе владельца: 12 находок средней важности и
   оценка многословия.
2. **Minimum** – правка одной строки на находку 18–29; дубли заменить ссылкой на
   одно место.
3. **Cost** – правки текста в существующих файлах.
4. **Cheaper** – нет.
5. **Known limit** – сокращение по находке 30 – отдельные карточки.
6. **Cause** – правила и скиллы повторяли соседние правила своими словами.

### Changes along the way

- Находка 22: обход команды `next` текстом в `/lead` отменен по второму мнению –
  это второй способ; правка причины в `runner.py` – карточка `runner-next-local`.
- Находка 27: отметку к концу пункта не привязали – `findings.sh` склеивает пункт
  со следующим абзацем, 3 старые карточки падали. Проверка требует slug после
  стрелки.
- Второе мнение: еще «if present» в `/go`, `waits` в `artifacts.md`, порядок фразы
  в `reporting.md`, точная формулировка `SETUP.md`.

## Находки

### Средняя важность – расхождение копий и путаница

18. `artifacts.md` (шаблон): `WORKFLOW.md` – курируемый файл; `WORKFLOW.md` и
    `/organize`: файл заменяет `update`.
    → instructions-audit-rest
19. `artifacts.md`: сначала предложение, потом правка; `reporting.md`: «Claude makes
    the edit and shows it».
    → instructions-audit-rest
20. `skill-boundaries.md`: «`/dev` proposing a commit» запрещено, ниже разрешено
    предложение коммита; `/commit` «Intermediate commits» читается как общее
    поведение.
    → instructions-audit-rest
21. `template/.claude/skills/close/SKILL.md` ссылается на `template/WORKFLOW.md` –
    в развернутом проекте такого пути нет.
    → instructions-audit
22. Локальное слияние описано дважды и по-разному: `next` runner (`merge --ff-only`
    без rebase, попытки остаются) и `/close` шаги 4–5; в пакете `git branch -d`
    после rebase отказывает.
    В пакете `git branch -D` после `git cherry` – здесь; `next` runner –
    → runner-next-local
23. `/go`: «Решил без вас» и «Decided without you»; `/lead` ищет английские имена
    разделов, отчет пишется на языке общения.
    → instructions-audit-rest
24. `/next` ждет колонку milestone от `workflow.sh tasks`, ее печатает только
    `roadmap`.
    → instructions-audit-rest
25. `/task` не пишет `priority` и `created`; `/retro` считает по `created`.
    → instructions-audit-rest
26. `waits` для «нет случая» (`simplicity.md`, `/roadmap`) против определения
    «внешнее событие» в `artifacts.md`; значение не задано.
    → instructions-audit-rest
27. `scripts/findings.sh` считает отметкой любую стрелку; память сессии разрешает
    статус «ждет решения владельца», которого нет в `CLAUDE.md` и скрипте.
    → instructions-audit-rest
28. `uninstall.sh` удаляет `CLAUDE.md` и `.context/`, даже если они были в проекте
    до установки; `SETUP.md` обещает их сохранить. Поведение описано в `SETUP.md`,
    не изменено: установщик не записывает, чей был `CLAUDE.md`.
    → instructions-audit-rest
29. Мелкое: `/writing-style` смягчает запрет длинного тире; hotfix-карточка при `pr`
    не удаляется; `artifacts.md` ссылается на `## Milestones` без «if present»;
    `WORKFLOW.md` просит заполнить плейсхолдеры, которые заполняет установщик.
    → instructions-audit-rest
31. Корневой `CLAUDE.md`: `/architect` «no edits», а скилл пишет план в карточку;
    `CONTRIBUTION.md` – устаревшая копия `CLAUDE.md` без `/lead`. Оба файла
    курируемые: правка только после «да» владельца на показанный текст. «Да» –
    2027-01-01. → instructions-audit-rest

### Многословие и дубли

30. Оценка агентов, слов можно убрать без изменения поведения: правила и
    `CLAUDE.md` – ~1 100 из ~4 400 (25%); цепочка `lead`–`close` – ~3 200 из ~9 900
    (`lead` 4 150 → ~2 000: пакет, приемка и инцидент – в отдельные файлы);
    остальные скиллы – ~2 750 из ~8 700 (`run-script`, `rehearsal`, `roadmap`
    повторяют skeleton и правила). Повторы одного правила: второе мнение – 5 мест,
    наблюдатель и `finish-merge` – 4, `LEAD=auto` – 5, «ADR пишет только владелец»
    – 6. `/next` можно влить в `/architect`.
    → shorten-rules, shorten-lead, shorten-stand-skills
