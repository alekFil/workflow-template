---
name: commit
description: "Commit changes: show the diff, wait for confirmation, split by type, add the task trailer. Only on the owner's explicit /commit."
disable-model-invocation: true
argument-hint: "[--force] [what to include]"
---

# Commit changes

Settings – `.claude/workflow.conf`, current task – `.claude/rules/artifacts.md`.

## Arguments

- `--force` – skip the confirmation of step 3: commit at once. The list of step 3 is
  still printed, in the report. `--force` never bypasses hooks or checks.
- Other text – what to include or leave out, in the owner's words.

## Two repositories

- **Code repository** – `CODE_DIR`.
- **Context repository** – the root, where `.claude/` lives.

With `CODE_DIR=.` they are the same repository. In devmeta profiles (`CODE_DIR=code`)
commit each one separately: `git -C code ...` for code, `git ...` for context. Never
add workflow files (`CLAUDE.md`, `.claude/`, `.context/`, `docs/` of the context
repository) to the code repository.

## Algorithm

### 1. Make sure the task card is up to date

All changes outside the plan scope are documented in `### Changes along the way` of
the current card. If that section is empty – the implementation matches the plan.

### 2. Check there is something to commit

Run `git status` in each repository. If both are clean – report: "Nothing to
commit, working directory is clean."

A card deleted outside `/close` (`/roadmap`: "Done") is a closed task: its commit
carries the trailer `Closes-Task: <slug>`, and `Milestone: <value>` if the card had
one.

### 3. Show the list of changes and ask for confirmation

In `MERGE_MODE=pr` with `PROFILE=project` sort every change by its branch
(`.claude/rules/branching.md`, «No direct commits in `pr`»). Print the branch above
each group of the list. `--force` does not lift these rules.

| Change                                              | Branch                                 |
| --------------------------------------------------- | -------------------------------------- |
| Code and card of the current task                   | the current task branch                |
| The card of a task taken now, from `main` or `dev`  | new `feature/<slug>`, its first commit |
| An edit of a card that has an open task branch      | that task branch                       |
| Any other change without a task card                | the context branch                     |

- Other changes without a task card: cards for later, `/roadmap`, discussions,
  summaries, ADRs, a fix without a card.
- The context branch is the output of `.claude/scripts/workflow.sh context-branch`.
  The command fails when `origin` does not answer or two context branches are open:
  report its message and stop.
- A card has an open task branch when a local branch `feature/<slug>`,
  `hotfix/<slug>` or the card's `branch:` exists. If it is not the current branch,
  ask the owner where the edit goes, also with `--force`.
- A card deleted as done (`/roadmap`: "Done") goes to the context branch with
  its `Closes-Task:` trailer.

With `MERGE_MODE=local`, or in devmeta profiles, there is no context branch: commit on
the current branch. In devmeta profiles, in `MERGE_MODE=pr`, a code change
on `main` or `dev` of `code/` goes to a new branch `feature/<slug>`: the slug of the
card being worked on, otherwise a short name of the change.

With `--force` – print the list and go on to step 4 without waiting.

```text
Will commit (code):
  A  src/model/trainer.py
Will commit (context):
  M  .context/tasks/add-trainer.md

Confirm or clarify what to include.
```

With one repository – one list. Wait for explicit confirmation.

If step 3 named a new task branch, create it now from the integration branch.
Uncommitted changes move with it:

```bash
git -C <CODE_DIR> fetch <remote>
git -C <CODE_DIR> switch --no-track -c feature/<slug> <remote>/<integration branch>
```

If git refuses because the changes conflict, or the local integration branch has
commits that are not on the remote – stop and report. Never stash or reset.

Changes for the context branch are committed only by `context-commit`, one call per
commit of step 4, with the paths of that commit relative to the repository root:

```bash
.claude/scripts/workflow.sh context-commit -m "docs: card usage-alerts" \
  -m "Why: ..." -- .context/tasks/usage-alerts.md
```

- From the integration branch or a finished context branch, the command commits into
  the context branch and moves the owner there. The other uncommitted files move
  along and stay uncommitted.
- From a task branch it commits without a checkout: the task branch stays, the paths
  return to its HEAD in the work tree and the index. Make the commits of the task
  branch first, then the context commits.
- On the open context branch it is a usual commit of the paths.
- If it refuses (the change does not apply to the context branch, other files block
  the switch, a hook), it changes nothing: report its output and stop. Never stash or
  reset.

### 4. Determine commit type and order

| Prefix      | When to use                                 |
| ----------- | ------------------------------------------- |
| `feat:`     | new functional code                         |
| `fix:`      | bug fix                                     |
| `docs:`     | documentation only                          |
| `refactor:` | refactoring without behavior change         |
| `test:`     | adding or changing tests                    |
| `chore:`    | infrastructure, configuration, dependencies |

If changes are mixed – split into multiple commits. The task card goes first
(`docs: plan <slug>`), then the implementation.

In a contribution profile the code repository follows the upstream commit
conventions (`CONTRIBUTING`, recent `git log`) instead of this table.

### 5. Task trailer

With `CODE_DIR=.` every implementation commit carries the trailer `Task: <slug>`:

```text
feat: short description of what was done

Why: one or two sentences, when the reason is not obvious.

Task: add-trainer
```

In devmeta profiles code commits carry no workflow trailers: the public history
stays clean.

**`Why:` section** – for fixes and non-obvious changes: the constraint, incident or
trade-off behind the choice. This is where operational context lives; most tactical
decisions do not belong in ADRs (`.claude/rules/adr-discipline.md`). Skip it for
cosmetic changes.

### 6. Execute and report

```text
Committed: {commit message}
Context branch: feature/context-<date>, <N> commits after the last /close
```

The second line only when a commit went to the context branch: `<N>` is
`git rev-list --count <context branch> --not origin/<integration branch>
origin/<context branch>`; without `origin/<context branch>` (never pushed) leave it
out.

## Intermediate commits

After creating or modifying files within a task, offer:

> Created/updated `<path>`. Commit now or group at the end of the task?

- **"now"** – commit immediately
- **"group"** or silence – accumulate, commit in the final commit

## Constraints

- Do not `git push`: `/close` pushes branches (`.claude/rules/branching.md`)
- Wait for confirmation before committing, unless the owner passed `--force`
