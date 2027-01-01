---
name: go
description: "Run a discussed task end to end without stopping: plan, implement, polish, verify, commit, close. Only on the owner's explicit /go."
disable-model-invocation: true
argument-hint: "[task | next N] [--runner]"
---

# /go

Run the whole task end to end without stopping: plan → check the plan → implement →
polish → verify with code review → commit → close.

`/go` is the owner's explicit permission to chain `/check-plan`, `/commit`, `/dev`,
`/polish`, `/code-review`, `/commit` and `/close` in one run
(`.claude/rules/skill-boundaries.md`). Decisions are taken in the discussion before
`/go`; the owner waits for the finished result, not for questions.

$ARGUMENTS

Settings – `.claude/workflow.conf`; cards – `.claude/rules/artifacts.md`; branches –
`.claude/rules/branching.md`.

## Arguments

- `<slug>` or a phrase – the task to run; none – the current task card.
- `next N` – a chain of the first N open cards, see «Chain» below.
- `--runner` – the runner (`.claude/scripts/runner.py`) runs this `/go` in a sandbox
  and delivers the branch itself: with `MERGE_MODE=pr` it pushes it and opens the
  pull request; with `local` it brings the branch back and pushes nothing. Changes
  step 8 and the report; everything else stays the same.

## Chain – `next N`

1. **Pick.** Take open cards from `.claude/scripts/workflow.sh roadmap` in order of
   `depends`, then `priority`. Skip cards of a milestone the owner postponed
   (`PRODUCT_FILE`, section `## Milestones`, if present), cards with `waits`, cards
   whose `depends` is outside the chain and still open, and cards whose work belongs
   to the owner (another machine, consoles, production servers). A card the owner
   names in the arguments is taken even if a rule above skips it. Print the chosen
   list and the skipped cards with the reason, then start without waiting.
2. **One branch.** The branch is `feature/<slug of the first card>`. Each card runs
   steps 3–7 of the algorithm on it: its plan, code, polish, checks and commits with
   its own `Task:` trailer. A finished card is deleted at once by its own commit
   `chore: close task <slug>` with `Closes-Task:` (and `Milestone:`).
3. **Stops.** A hard stop on a card ends the chain there: the finished cards stay on
   the branch, the stopped card keeps its card and status. Then run step 8 for what
   is done.
4. **Close.** Step 8 once for the whole branch. The cards are already deleted, so
   `/close` skips its card step. A pull request title is the title of the first card
   plus `+ N more`.
5. **Report.** One section per card: what was done, "Decided without you", ADR
   candidates; then the skipped cards and where the chain stopped.

A card that was never discussed gets more decisions by the rule below. Say in the
report which cards went without a discussion.

## Algorithm

1. **Card.** Find the current task card. If there is none, create it from the
   discussion as step 4 of `.claude/skills/task/SKILL.md` says, with `## Simplicity`.
2. **Branch.** In the code repository, if not on the task branch of the card
   (`feature/<slug>`, `hotfix/<slug>` or the card's `branch:`) – create
   `feature/<slug>` from the integration branch (`.claude/rules/branching.md`).
3. **Plan.** If the card has no `## Plan`, write it from the discussion in the
   Architect format (`.claude/skills/architect/SKILL.md`) and set
   `status: in-progress`. Then run `.claude/skills/check-plan/SKILL.md` on the card,
   also when the plan came from `/architect`: confirmed findings change the plan at
   once. Commit the plan with the fixes: `docs: plan <slug>`.
4. **Implement.** Follow `.claude/skills/dev/SKILL.md` with two exceptions: the
   decision rule below replaces "stop and ask", and after implementation go on to
   step 5 instead of reporting. Write tests for new code.

   While you work, after an edit run only the tests of the touched files, by the
   command `CLAUDE.md` of the project names for it. If it names none, run the test
   files of the touched module. The full test suite, the linters and the type checks
   run in step 6, once before each commit.
5. **Polish.** Call `/polish` with the `Skill` tool (`skill: polish`) on the task
   diff: the runner counts the step only by this call. Apply every finding you would
   recommend; skip the rest. No per-item confirmation.
6. **Verify.** Run every item of `### Verification` that can run here, plus the
   project checks for the touched parts (`CLAUDE.md` → Environment and commands:
   tests, linters, type checks). Fix failures and rerun until green. Items that need
   the owner or an external environment – list them as not run, with the reason.
   Then call the built-in `/code-review` with the `Skill` tool (`skill: code-review`,
   `args: medium --fix`) on the uncommitted diff of the card: the runner counts the
   step only by this call. Check each applied fix, revert a wrong one, and
   rerun the checks of the touched parts until green. Bugs it finds outside the
   card's diff go into the report, not into the code.
7. **Commit.** Follow `.claude/skills/commit/SKILL.md` without the confirmation
   steps: split by type, trailers and `Why:` as usual.
8. **Close.** Run `.claude/skills/close/SKILL.md`. In `MERGE_MODE=pr` the run ends
   with an open pull request and a running watcher; on `MERGED` finish pass 2 right
   away.

   With `--runner`: run steps 1–5 of `/close` and stop there. In `MERGE_MODE=pr`
   step 5 ends with the push to `origin` of the sandbox, as step 5 prescribes: the
   runner takes the branch from there. Do not run `gh pr create`, do not give a link
   to create the pull request, do not start `watch-merge`, never run pass 2. Move
   the ADR candidates of the card into the report.
9. **Report** (format below).

## Decision rule – forks the discussion did not cover

Do not stop. Take the option you would recommend, record it in
`### Changes along the way` of the card, and list it in the report under "Decided
without you", so the owner can review it in the history. A decision that may deserve
an ADR goes into the report as an ADR candidate – never write the ADR yourself
(`.claude/rules/adr-discipline.md`). A stop signal of `.claude/rules/simplicity.md` is
such a fork: take the minimal change of the cause, and the rest goes into the report
as proposed cards.

## Hard stops – `/go` does not lift these

Stop, describe the problem and options, wait for the owner:

- owner-only steps: `git push` beyond what `/close` does in `MERGE_MODE=pr`, merge
  `dev` → `main`, release tags, external consoles and accounts;
- deploy and anything that reads or writes production or real user data;
- a conflict with an accepted ADR or with the product boundary and non-goals in
  `PRODUCT_FILE`;
- failing tests or checks that cannot be fixed within the task. Never disable, skip
  or weaken a test or check to get through;
- a rebase conflict in `/close`;
- a step on a dev stand or another machine: `/go` writes the script by `/run-script`,
  pushes the branch in `MERGE_MODE=pr`, and the owner runs it;
- an action that is destructive or hard to reverse outside the task branch.

## Time is not a reason

- Never skip a step of the chain (`/check-plan`, `/polish`, `/code-review`) or a
  required command of the project (`CLAUDE.md`: generation, migrations, linters) to
  save time. A previous run that hit the time limit changes nothing.
- When time runs out, the run stops; a stop by the time limit is allowed, a skipped
  step is not. The runner keeps uncommitted work of a stopped run in its attempt
  branch or `attempt.diff`, so the code is committed at step 7.
- Never deviate from a requirement of the card and never weaken the threshold of
  your own test. A requirement you cannot meet, or one that contradicts the code,
  goes into the report under "Deviations from the card".
- A test that failed and passed on a rerun is flaky. Name it in the report with the
  output of its failure. Never rerun the suite until it passes.

## Report

In the communication language (`CLAUDE.md` → Language), by
`.claude/rules/technical-text-style.md` when the language is Russian. Section names
stay in English as written here: `/lead` finds the sections by them.

- "Deviations from the card" – the first line of the report when there is one: the
  requirement, why it is not met, what was done instead;
- what was done, with the branch, the commits and where they went (merged or pull
  request);
- verification: what ran and passed, what was not run and why. "Not run" never holds
  a step of the chain or a required command of the project: if one did not run, the
  run is not complete, and the first line of the report says so;
- "Flaky tests" – each test that failed and passed on a rerun, with the output of the
  failure, or "none";
- a risk names the steps, the expected and the actual behaviour; a risk without them
  is not reported;
- "Decided without you" – decisions taken by the rule above, or "none";
- ADR candidates, or "none";
- what remains for the owner: push, release, review, steps outside this machine.

With `--runner` the report does not say whether a pull request exists or whether the
branch is merged: the run cannot know it. It says that the runner delivers the
branch, and what remains for the owner leaves out push and the pull request.
