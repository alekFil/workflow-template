---
name: retro
description: "Retrospective: count the period by metrics – commits, cards, actions of the last retro, permanent checks, runner runs – on one screen, write a short file to .context/history/retros/ and turn actions into task cards. Use when the owner types /retro."
---

# Retrospective

A report by metrics on one screen: numbers, the change since the last retrospective,
2–3 conclusions, actions as task cards. Numbers, not an essay: a retrospective is
worth what it counts.

Settings – `.claude/workflow.conf`; cards – `.claude/rules/artifacts.md`.

## Algorithm

### 1. Period

The period starts at the date of the last file in `.context/history/retros/` and ends
today. Without a previous retrospective – the last 90 days; say so in one line.

### 2. Count

Every number comes from a command, not from memory. Where there is no data, write one
line `нет данных: <why>` and go on.

**Actions of the last retrospective.** Take the section «Действия» of the last file.
For each action: the card it links, and its state – closed
(`.claude/scripts/workflow.sh done`), open (`workflow.sh tasks`), rejected, or no
card.

**Commits.** `git log --since=<start> --no-merges` in the code repository
(`CODE_DIR`):

- all commits;
- commits without code: every changed file is a workflow file – `.context/`,
  `<DECISIONS_DIR>`, `<PRODUCT_FILE>`, `CLAUDE.md`, `CONTRIBUTION.md`,
  `template/WORKFLOW.md`. Give the share in percent.

**Cards.**

- opened in the period: card files added after the start
  (`git log --diff-filter=A --since=<start> -- <TASKS_DIR>`);
- closed in the period: lines of `workflow.sh done` after the start;
- open longer than 30 days: open cards by their `created` field.

**Checks.** The size and time of the permanent checks:

- tests of the project: their number and the time of the project check
  (`RUNNER_CHECK`), if a recent run shows it;
- `run/checks/`, if the project has it: the number of files and the time of the last
  rehearsal – the first and the last line time of the newest
  `run/logs/run_linux-*.log` that ran `checks_run`.

**Runner runs.** Results lie in
`~/.cache/workflow-runner/<name of the repository
root>-*/<slug>-<stamp>-<pid>/result.json`
(`XDG_CACHE_HOME` replaces `~/.cache`). Take the runs whose stamp falls into the
period.

- runs by `mode`: `agent` and `accept-only` (no field – `agent`), each by `status`:
  `finished`, `check-failed`, `incomplete`, `kept-check-changed`, `accept-broken`,
  `accept-unreviewed`, `timeout`, `limit`, `error`, `stopped`;
- for each run that is not `finished`: the task and the `reason`; for `check-failed`
  the failed lines of `check-task-after.log` next to `result.json`;
- the sum of `cost_usd`;
- flaky tests: the tests that the `report` of the runs names under «Flaky tests»,
  and the cards about a flaky test opened in the period. A test counts once, with the
  number of runs that name it;
- fixes of the lead: commits of the task in the integration branch (`Task: <slug>`,
  `Closes-Task: <slug>`) whose subject is not in the `commits` of a `finished` run,
  and every task closed after a run that was not `finished`. A task closed by a
  `finished` run of `accept-only` is not a fix of the lead.

### 3. Compare

Put each number next to the same number of the last retrospective, when it has one.

### 4. Present the report

One screen, in the communication language (`CLAUDE.md` → Language), by
`.claude/rules/technical-text-style.md` when the language is Russian. The Russian
headings below are an example.

```text
## Ретроспектива YYYY-MM-DD – период с YYYY-MM-DD

### Действия прошлой ретроспективы
- <действие> – <карточка>: закрыта | открыта | отклонена | нет карточки

### Цифры
- коммиты: N, без кода: N (N%) – было N%
- карточки: открыто N, закрыто N, открыты дольше 30 дней: N
- проверки: тестов N (N с), `run/checks/` N (репетиция N мин) – было N, N
- прогоны Runner: N, finished N, check-failed N, другие N; стоимость $N
- нестабильные тесты: N (<тест> – N прогонов) – было N
- правки лидера после прогона: N

### Выводы
- 2–3 вывода, каждый опирается на цифру выше

### Действия
- карточка `<slug>`: <что и зачем>
- кандидат в ADR: <решение>
```

An action not done since the last retrospective comes first. If it was carried twice
already, the conclusion says so and proposes to do it now or to reject its card.

Then ask one question: what to change, and whether to add the listed cards.

### 5. Write

After the owner's answer:

- write `.context/history/retros/YYYY-MM-DD.md` – the report of step 4 with the
  owner's corrections, the cards named by slug;
- create the confirmed cards as `.claude/skills/task/SKILL.md` describes. One answer
  of the owner confirms the whole list.

Report: «Записано в `.context/history/retros/YYYY-MM-DD.md`, карточки: `<slugs>`».

ADR candidates stay in the report: only the owner records ADRs with `/record`
(`.claude/rules/adr-discipline.md`).

## Constraints

- No files change before the owner's answer.
- File name: `.context/history/retros/YYYY-MM-DD.md`, no `retro-` prefix.
- No sections «what went well» or «patterns»: a conclusion without a number is not
  part of the report.
- Do not commit (`.claude/rules/skill-boundaries.md`).
