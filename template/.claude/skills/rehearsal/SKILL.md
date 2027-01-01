---
name: rehearsal
description: "In a project with a dev stand and a production rollout (run/ exists): rollout rehearsal along the production path: production state, base on production images, rollout by the runbook files, regression against the base, all behaviour checks of run/checks/, rollback. Use when the owner types /rehearsal and before any release whose runbook changes production."
argument-hint: "[release]"
---

# Rollout rehearsal on the dev stand

Triggered by: `/rehearsal`, and before any release whose runbook changes production (new
image, migration, configuration). The rehearsal is a `run/run_linux.sh` script, so
everything in `.claude/skills/run-script/SKILL.md` applies; this skill adds what a
rehearsal must contain.

Project facts – how the stand is brought up, which images and configuration are on
production now, which test cases exist and on which path they are valid – live in
`.claude/stand.md`. Read it before writing the script.

---

## What a rehearsal is

The rollout of the release on the dev stand along the production path: the stand is
first put into the **current production state**, then the runbook of the release runs
with its own files, and the production traffic the release must not change is
compared before and after. A fresh stand proves nothing about the rollout.

The previous rehearsal is the template: only the scenario is rewritten, `run/stand/`
and `run/checks/` are kept and grow (`/run-script`, step 2). New behaviour is always a
file in `run/checks/`, never a step of the scenario.

---

## Algorithm

### 1. Pin the production state

Read the production state from `.claude/stand.md` and `run/stand/prod.sh`. Check
them against the previous release runbook. If they disagree, ask the owner. Write
down:

- image versions on production of every service the release touches – the application,
  workers, external services and their stubs;
- schema revision;
- configuration: which files (SQL, settings), in which order, produce the production
  configuration (a fixed copy of production plus the runbook steps applied since);
- schedules that are on or off in production;
- known limitations recorded in ADRs – behaviour that production has and accepts.

If something is not known – ask the owner before writing the script
(`/run-script`, «First run in a project»: a guessed state).

### 2. Decide what must stay the same and what must change

Two lists, each item with an expected value:

- **Unchanged** – the paths the release does not touch. They are compared base vs
  release on the same requests, never against expectations written by hand. Use only
  test cases valid on the current production path: cases written for an older path
  (before a switch) produce errors that are production's known limitations, not
  regressions.
- **Changed** – the new behaviour. Each item is a file in `run/checks/` with the header
  `Since: next`, added in the branch of the feature. Each item is checked directly, with
  the condition that triggers it. Time-based behaviour (delays, TTLs, "after one hour")
  is checked by moving the data in time (shift `created_at` back), not by sleeping.

Every new check must be able to fail. For each assertion name the broken behaviour it
catches; a `Since: next` check that would also pass on the production images checks
nothing. A check that ends without an assertion on the outcome (row status, answers to
an external party, counter) is not a check.

Before handing the script to the owner, give the new and changed checks to a subagent
that has no context of this conversation: it compares them with `src/` and looks for
missed assertions, checks that pass on broken code, and races in test helpers. Fix what
it finds before the stand run.

Then go through the existing checks. If the release changes a behaviour on purpose,
update its check in the same branch and name the ADR in the commit. If it does not – the
check stays as it is, and its failure is a regression. Never delete or weaken a check
to make a run pass.

### 3. Script structure

The 10 steps and their order – the header of
`.claude/skills/run-script/skeleton/run/run_linux.sh`. Each step names the runbook step
it executes. Beyond the header:

- **Preflight** – `/run-script`, step 3.
- **Images** – also pull new images of other repositories and print their digests.
- **Reset** – always, never a stand left from a previous run. Verify the production
  configuration by checksum or by reading it back. Start only the containers the
  script needs.
- **Base** – production versions of the changed services by a compose override file
  in a temp directory; load test data; record the time window of the base.
- **Rollout** – the runbook's own files (for example SQL in `deploy/config/<ver>/`)
  and the image switch, never paraphrased commands. Repeat each idempotent file once
  and check that the repeat wrote nothing.
- **Regression** – compare by «5. Comparison rules» below; any difference stops the
  run with the diff.
- **Behaviour checks** – one call, `checks_run`; `checks_verdict` at the end of the
  scenario fails the run.
- **Schema check** – also run the runbook's check files as written: they execute and
  return what the runbook promises.
- **Rollback** – never skipped: a rollout without a proven rollback is not rehearsed.

Do not rely on `set -e` inside `$(…)`: bash turns it off there, and a failed command
in a substitution does not stop the check. A call whose output is captured ends with
`|| stop "…"` (or `|| exit 1` inside a helper).

### 4. After the rollout to production

In the next branch that touches `run/`: update `run/stand/prod.sh` and the production
state in `.claude/stand.md` together, and replace `Since: next` with the released
version in the checks and in `run/checks/README.md`.

### 5. Comparison rules

- Compare by the keys of the domain (for example client and model type), last answer in
  the window, excluding fields that differ by construction (request ids, record ids,
  timestamps). Count the pairs and require a non-zero, expected count – "0 differences
  in 0 pairs" is a failed check.
- Compare outcomes of the processed records (status and error code), not only HTTP
  codes.
- Window boundaries with microseconds: second precision loses rows at the edges.

### 6. Read the result

Per `/run-script`, step 8. A passed run is read too: the lines of every new check must
show the expected values (outcomes, answer counts, pauses), not only `ок`.

Before calling a failure a regression:

- was the failing request valid on the current production path?
- is the behaviour recorded as a known limitation?
- does the base (production images) behave the same? If yes, it is not the release.

If the base itself fails – the stand is not in production state or the case is invalid
for it. Fix the script, not the code.
