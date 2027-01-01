# artifacts

Settings referenced below – `.claude/workflow.conf`.

## Three classes of shared text

Text that several branches edit is a source of merge conflicts. Every shared file
belongs to one class:

| Class              | Files                                                                     | Rule                                                                                                |
| ------------------ | ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Entity collections | ADRs, task cards, retros, discussions                                     | one file per entity; any index is generated                                                         |
| Derived state      | `.context/status.md`, `<DECISIONS_DIR>/README.md`                         | generated only; on conflict regenerate, never merge by hand                                         |
| Curated singletons | `<PRODUCT_FILE>`, `.context/blueprint.md`, `CLAUDE.md`, `CONTRIBUTION.md` | edited rarely and on purpose; the agent proposes edits and applies them only after the owner agrees |

`.context/status.md` is not committed (`.gitignore`): `/report` regenerates it.

Exception: `/summary` applies its edits of `.context/blueprint.md` without the
agreement step (`.claude/rules/skill-boundaries.md`).

## Where things live

- `<PRODUCT_FILE>` – what the product is and why: purpose, users, principles,
  non-goals, product boundary. Only the owner decides its content: the agent
  writes an edit only after the owner's «yes» to the shown text.
- `<DECISIONS_DIR>/` – ADRs, one file each, and the generated `README.md` index.
- `<TASKS_DIR>/<slug>.md` – task cards.
- `<TASKS_DIR>/<slug>.accept.sh` – optional acceptance script of one task for the
  runner, not in git: the agent that does the task must not see it. Exit code 0 means
  accepted. After a successful run the runner keeps its copy next to the run log and
  deletes it here; `/lead` turns its checks into permanent tests of the project or
  files of `run/checks/`.
- `<TASKS_DIR>/<slug>.accept.ok` – the mark of the acceptance script after the second
  opinion, not in git: `workflow.sh accept-ok <slug>` writes the SHA-256 of the
  script. The runner runs only a script that matches its mark and deletes the mark
  with the script.
- `.context/blueprint.md` – how the system is built: components, flows, data,
  infrastructure. No purpose, no ADR table, no list of implemented features.
- `.context/discussions/` – team discussions between people.
- `.context/history/retros/YYYY-MM-DD.md` – output of `/retro`.
- `.context/notes/` – private, not in git: drafts of the owner's dialogues with the
  agent.

## Task cards

A card is a file `<TASKS_DIR>/<slug>.md`. The slug is lowercase `a-z0-9-` and is also
the branch name: `feature/<slug>`.

```markdown
---
title: "Add folder permissions"
status: next
priority: 2
created: 2026-11-26
---

# Add folder permissions

What and why, in a few sentences.
```

- `status`: `next`, `in-progress` or `rejected`. Lower `priority` goes first.
- `branch` (optional): the task branch when it is not `feature/<slug>`
  (`.claude/rules/branching.md`).
- Optional roadmap fields, one line each (`/roadmap`, `workflow.sh roadmap`):
  - `milestone` – the stage of the card: `v2`, `mvp`; a card without it has no
    milestone;
  - `depends` – slugs of cards that must close first, comma-separated;
  - `waits` – an external event the card waits for: "the customer's answer", or
    "a real case" for a card without a case (`.claude/rules/simplicity.md`);
  - `blocks` – what the wait holds: work, a run, a delivery, or "nothing"; set
    together with `waits`.

  The direction of each milestone (two or three lines) lives in `<PRODUCT_FILE>`,
  section `## Milestones`, if the file has it. There is no roadmap file: the
  roadmap is generated from cards.
- `/architect` adds the `## Plan` section to the card and sets `in-progress`.
- `/close` deletes the card of a finished task. The deleting commit carries the
  trailer `Closes-Task: <slug>`, so the history of done tasks is
  `.claude/scripts/workflow.sh done`. There is no list of done tasks in files.
- Implementation commits carry the trailer `Task: <slug>`, so
  `git log --grep "Task: <slug>"` shows the whole task. Exception: in devmeta
  profiles code commits carry no workflow trailers – the context repository commit
  of `/close` lists the code commits instead.
- A rejected card stays, with `status: rejected` and a `## Reason` section: the date
  and the reason in one or two sentences. The idea is not proposed again. An
  architectural rejection is an ADR instead.
- Sections defined elsewhere: `## Simplicity` (`.claude/rules/simplicity.md`),
  `## ADR candidates` when a decision may deserve an ADR
  (`.claude/rules/adr-discipline.md`).
- Open tasks: `.claude/scripts/workflow.sh tasks`.

**Current task** – the card whose `branch:` field equals the current branch of the
code repository, or whose slug matches it (`feature/<slug>`, `hotfix/<slug>`). If no
card matches and the branch is `main` or `dev`, the single card with
`status: in-progress`; if there are several, ask. A task branch without a matching
card has no current task: never take another card for it.

The `## Plan` section is task-local: it exists only while the task is open and goes
away with the card.
