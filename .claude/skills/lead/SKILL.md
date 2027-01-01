---
name: lead
description: "Lead a task from the owner's plain words to a pull request: card, acceptance script, second opinion, the owner's go-ahead, runner, review of the result. Use when the owner types /lead, or, with LEAD=auto in .claude/workflow.conf, asks in plain words for a change in this project or names a card to do."
argument-hint: "[request | slug]"
---

# /lead

The lead session takes a request of the owner in plain words and brings it to a pull
request, or to a task branch with `MERGE_MODE=local`. The session sets the task,
prepares the acceptance, starts the runner and checks the result. An agent in the
runner sandbox writes the code. The owner decides; the session does the rest.

Claude starts this skill on its own only with `LEAD=auto` in `.claude/workflow.conf`.
With `LEAD=manual` or no key, only the owner starts it with `/lead`.

Settings – `.claude/workflow.conf`; cards and acceptance scripts –
`.claude/rules/artifacts.md`; branches – `.claude/rules/branching.md`; the runner –
`template/WORKFLOW.md`, section «Runner».

## Arguments

- A request in plain words, or the slug of a card.
- None – ask the owner what should change.

## Choose the path

| Path    | When                                                   |
| ------- | ------------------------------------------------------ |
| Runner  | Code, and any result a script can check                |
| By hand | Text the owner judges: skills, rules, cards, documents |

Tell the owner the chosen path in one sentence. The owner can change it. Several
tasks for one go are a batch: read `.claude/skills/lead/batch.md` now.

## Runner path

1. **Clarify.** Ask only what cannot be decided without the owner. Take the rest by
   the option you would recommend and list it in step 6.
2. **Card.** Write the card `<TASKS_DIR>/<slug>.md` or complete it. State the
   request and the decisions of the owner in your own words, each decision with its
   date. Never quote the messages of the owner. Name what must change, what must
   stay, and what is out of scope. Leave the card uncommitted on the integration
   branch: the runner takes it as the first commit of the task branch.
   - A change of a public contract (an API, a file format, a schema): the old calls
     go under what must stay, working from the first attempt.
   - Each threshold of the acceptance (time, size, count) comes from the owner. If
     the request names none, ask for a number before step 3 and write it into the
     card. Never set a threshold yourself.
   - The card holds the estimate («Size of the task») and `## Simplicity`
     (`.claude/rules/simplicity.md`). A stop signal goes to the owner before step 3.
   - Data as a list (files, rows, users): the card names the working volume from
     `<PRODUCT_FILE>`; if it names none, ask the owner before step 3. The
     acceptance measures the time on this volume with a margin of 2 times, on
     synthetic data that a script of the project builds. The card names the
     conditions: the worst of 3 measurements, the data and the role as in the
     product. The agent measures in the same conditions.
   - Findings of a previous run go into the card without words about the time limit
     or the timeout. Never ask the agent to hurry. A task that does not fit
     `RUNNER_TIMEOUT` is split («Size of the task»), or the limit is raised after the
     owner's «yes».
3. **Acceptance script.** Write `<TASKS_DIR>/<slug>.accept.sh` by «Acceptance
   rules» and `.claude/skills/lead/acceptance.md`; read that file now. Run the script
   on the current code: it must fail, and fail on the points the task is for.
4. **Second opinion.** Start one fresh reviewer with the `Agent` tool
   (`general-purpose`, never `fork`, edits nothing in the repository). It may build
   variants in a temporary copy outside the repository. Two steps:
   - it gets the card only and lists its own checks, and names what in the card is
     too much or a workaround by `.claude/rules/simplicity.md`;
   - then it reads the script and names gaps: a missing check, a wrong check, a bad
     solution the script accepts.
5. **Fix.** Verify each finding as `/check-plan` step 3 does. Fix the script. Run it
   again on the current code: it must fail. Compare the task with its estimate: a
   task that grew more than twice stops here, see «Size of the task».

   Build a good solution in a temporary copy only when it takes a few lines and a few
   minutes; the script must pass on it. Otherwise skip it: a larger solution is the
   task itself.

   Then mark the script: the runner starts no agent for a script without the mark or
   changed after it (`accept-unreviewed`).

   ```bash
   .claude/scripts/workflow.sh accept-ok <slug>
   ```
6. **Ask the owner.** Show the statement of the request from the card, then the
   checks in plain words, grouped: what must appear, what must stay, what only a
   person can judge in the diff. Add what the second opinion found, the decisions of
   step 1, and what the run does: in `MERGE_MODE=pr` pushes the branch and opens a
   pull request, uses the subscription. End with the question.
   Without an explicit «yes» the runner does not start. The «yes» also confirms the
   statement of the request. A batch gets one «yes» for all its tasks («Batch»).
7. **Run.** On the integration branch, from the repository root, in the background
   (Bash with `run_in_background`):

   ```bash
   python3 .claude/scripts/runner.py <slug>
   ```

   Do not poll: the notification comes when the runner exits. Read the JSON result.
   If the run ends with `check-failed`, follow «After `check-failed`» below.
8. **Review.** Read the diff of the task branch, the `report` of the agent, its
   decisions and what it did not check. Check here what can be checked here. Read the
   places only a person can judge. Where the report contradicts the JSON (push, pull
   request, status), the JSON is right.
   - Pass to the owner verbatim the sections of the report «Deviations from the
     card», «Not run», «Decided without you», «ADR candidates» and «Remains for the
     owner». A deviation from the card is a question to the owner.
   - «Not run» holds a step of the chain or a required command of the project: do
     not ask for a merge. Run the command of the project on the task branch first.
     A missing `/check-plan` needs a new run of the agent: it counts as the repeat
     of «Run limits».
   - Each flaky test of the report gets a card named after the test.
   - A risk without steps, expected and actual behaviour: check it yourself, or do
     not pass it on.
   - Explain each item of `changed_tests` of the result by the card. An item without
     a basis in the card is a question to the owner.
9. **Keep the checks.** When the run is `finished`, read the copy of the script:
   `accept.sh` in the folder of the run, next to its `result.json`. An
   `--accept-only` run has no `log`; its folder holds the copy. On the task branch,
   before the owner merges, turn each check into a permanent one:
   - the logic of the code – a test of the project in its own framework, so the
     project check (`RUNNER_CHECK`) runs it on every task;
   - behaviour that shows only on a running application – a file in `run/checks/`,
     if the project has it (`/rehearsal`): every rehearsal runs all of them;
   - a `[new]` check the tests of the agent already cover – skip it and name it in
     the report. A `[keep]` check always becomes permanent: the next agent may
     rewrite the tests of the agent.

   With `KEPT_CHECKS` in `.claude/workflow.conf`, the permanent checks go there: the
   runner refuses a run whose agent changed them. Run the full project check
   (`RUNNER_CHECK`) in one run with the new tests inside it, not the new tests alone.
   Then commit `test: keep the acceptance of <slug>` with `Task: <slug>`. In
   `MERGE_MODE=pr` push the task branch: the pull request updates. Outside a batch,
   uncommitted changes without a task go into the same push, each change as a commit
   of its own (`.claude/rules/branching.md`, «No direct commits in `pr`»). In a batch
   they wait for the batch branch (`.claude/skills/lead/batch.md`).
10. **Report.** Status, the pull request link, the decisions of the agent, your
    review, the kept checks, the use of the limits (`rate_limit`), the version the
    owner chose and the deferred cards, if the task grew. The new and changed tests
    of behaviour (the kept checks) go in plain words, one line per test: the owner
    reads this list instead of the code of the tests. In `MERGE_MODE=pr` ask for a
    merge only after a green pipeline of the pull request that you saw yourself; if
    you cannot see the pipeline, say so and do not ask for a merge. Then:
    - `MERGE_MODE=pr`: start the watcher of `/close` step 6 for the branch and the
      target of its pull request: the base of the run when `origin` has it
      (`--base`), otherwise the integration branch. On `MERGED` run the command
      from `next` and report.
    - `MERGE_MODE=local`: the command in `next` merges the branch. Run it only after
      the owner agrees.

If the run fails, name the status, the `reason` and the options. The log and the
sandbox are in `~/.cache/workflow-runner/`. `attempt` of the result names the local
branch `attempt/<slug>-<n>` with the work of the failed agent, and the file
`attempt.diff` if a hook of the owner refused the commit. Name them to the owner and
write what the attempt found into the card. Within «Run limits» choose a path
yourself and name it; beyond them the owner chooses:

- the attempt passes the acceptance (read its diff against the script) and its
  `run.jsonl` shows the calls of `polish` and `code-review`, which `--accept-only`
  does not check: `runner.py <slug> --accept-only --base attempt/<slug>-<n>`. The
  runner commits the closing commit; the run counts as an `--accept-only` run;
- the attempt needs more work, or lacks those calls: a run of the agent from it,
  `runner.py <slug> --base attempt/<slug>-<n>`;
- from scratch: a run of the agent from the integration branch.

After `incomplete` never use `--accept-only`, plain or with `--base attempt/...`: it
does not look for the steps. Run the agent from the attempt: the run counts as the
repeat of «Run limits».

Never commit in the sandbox of the runner or on the branch of the attempt, and never
bypass hooks: the runner delivers only the attempt as it saved it.

### After `check-failed`

Read the diff and the log of the failed check first: the script may be wrong, not the
code. The sandbox of the run stays and holds the finished branch. Before you call the
failure real, see what the check saw: the element it counted, the response it got.

- The code is wrong: report it. A new run of the agent goes as after a failed run
  (above): the branch of the attempt holds the finished branch.
- The failed check shows a change of behaviour (a kept call returns an error, a
  public contract changed): the owner decides whether the change stays. Never adapt
  the script to it.
- The script is wrong: fix only the clear mistake of the script (by «Acceptance
  rules» and `.claude/skills/lead/acceptance.md`), never the kept checks or the
  calls of the script to fit the result. Start a second opinion on the
  fix as in step 4: the card, the old and the new script, the log of the failed
  check. It answers whether the fix changes the expected behaviour or hides a defect
  of the product. Verify its findings and mark the fixed script with
  `.claude/scripts/workflow.sh accept-ok <slug>`. Then check it on the finished
  branch:

  ```bash
  python3 .claude/scripts/runner.py <slug> --accept-only
  ```

  The runner starts no agent: it runs the checks before on the base of the run and
  the checks after on the branch of the sandbox, then delivers the branch. Do not use
  `--base attempt/...` for a wrong script: that is a new run of the agent.

Never check the fixed script in your own copy, and never deliver the branch yourself:
only a `finished` run makes the task done. Name each fix of the script in the report;
a fix that adds a wait or a pause, or shrinks the data, also names the possible
defect of the product.

### Run limits

Per task, without a new «yes» of the owner:

- runs of the agent: 2 – the first and one repeat: for a real defect of the code (the
  card names what was wrong), after `incomplete` or after a missing step;
- `--accept-only` runs, with or without `--base attempt/...`: 3, each after the second
  opinion on its fix.

A run lost by your own mistake (started before the second opinion) does not count;
the report names it on a separate line. At the limit, set `waits:` and `blocks:` (what
the wait holds) on the card, say why the attempts failed, and propose: rewrite the
card, split the task, or drop it.

### Size of the task

Before the second opinion, estimate the task and write the estimate into the card:
the number of parts, the time of the runner, the number of merges the owner makes.

The second opinion, a review or a split into parts may grow the task. If the estimate
grows more than twice in any of the three numbers, stop before the run. Offer the
owner a choice with the estimate of each version:

- the full version: all the findings;
- the minimal version: the request as the owner said it.

The findings outside the chosen version become separate cards (`/task`). A security
finding of level High or Medium is never deferred: its fix is part of any version.
The card records the choice of the owner with its date.

## Batch

A batch is the tasks the owner named for one go: one «yes» in step 6, one pull
request at the end. Before step 1 of a batch, read `.claude/skills/lead/batch.md`.

## Acceptance rules

- The script checks the result, not the way: the agent chooses the solution.
- Before the run the script fails, and fails on the points the task is for.
- Each `[new]` line fails before the run by its comparison: the check ran and saw
  the old result. A broken script fails too, and it proves nothing: a syntax error,
  a tool that is not installed, a wrong path to a file of the project. Read the
  output of each failed `[new]` line before the run and name the absent behaviour
  that fails it.
- The script also checks what must not change: files of the owner, neighbor modes.
- The script prints one check line per check, so the reason of a failure is visible:
  `OK` or `FAIL`, a space, the marker `[new]` (must appear: fails before, passes
  after) or `[keep]` (must stay: passes before and after), a space and the text.
  Example: `FAIL [new] the field fits one line`. Before the run the runner stops with
  `accept-broken` when a `[keep]` line fails or no `[new]` line fails.
- A task that changes a public contract keeps its old calls: `[keep]` lines call
  them as an old client would.
- Tips for calibration, dates, waits, temporary files, web pages and exit codes –
  `.claude/skills/lead/acceptance.md`.
- Never rerun a test to get through (`a || a`): a test that passes on a rerun is
  flaky, and it gets a card named after the test.
- The agent does not see the script: the card holds neither its text nor its path.
- The script decides "passed or not". Never call a failed task done.
- A kept check changes or goes away only when an ADR cancels the behaviour. A failing
  kept check is a regression until the cause is found in the code.

## CI and the project check

Before the first task of a project, compare its CI (`.gitlab-ci.yml`,
`.github/workflows/`) with `RUNNER_CHECK` and `run/checks/`. Name to the owner each CI
job that can run here and is in neither, and a missing pin of the language version
of the CI image (`.python-version`, `.nvmrc`, `go.mod`).

## Handoff

After the report of step 10, after a task is delivered (`finish-merge` of a pull
request, the merge in `MERGE_MODE=local`, or `/close` by hand), and after each task
of a batch, rewrite
`.context/notes/handoff.md` (not in git) as a whole. The file holds the current state
only:

- the first line: the language line of `CLAUDE.md`;
- the decisions of the owner still in force, each with its date;
- the state of the batch, if a batch runs;
- the open pull requests and the watchers started for them;
- the questions to the owner.

Remove what is closed: merged pull requests, answered questions, finished tasks. The
file is not a log: the history of tasks lives in cards, commits and discussions.

The `SessionStart` hook brings the file back after compaction and `/clear`, at most
10 000 characters. A cut file ends with `[handoff truncated: …]`: read it whole and
rewrite it by this section before other work.

## By hand path

1. Write or complete the card as in step 2 of the runner path. One fresh reviewer as
   in step 4 reads the card and `.claude/rules/simplicity.md` and names what is too
   much or a workaround. Verify each finding as in step 5.
2. Create `feature/<slug>` from the integration branch and make the change.
3. Run the project checks for the touched parts.
4. Show the owner the diff in plain words, the key text quoted. End with the question.
5. After an explicit «yes»: commit by `.claude/skills/commit/SKILL.md` and close by
   `.claude/skills/close/SKILL.md`. The «yes» covers this task only.

A by hand task gets no acceptance script, and its only second opinion is the
simplicity check of step 1: the owner reads the result.

## Incident on production

A question of the owner about an error on production: read
`.claude/skills/lead/incident.md` before the first command.

## Messages to the owner

The owner may read from a phone.

- Short messages; one screen for the list of checks.
- No wide tables; lists instead.
- A question to the owner stands alone in the last paragraph and names the action.

## Constraints

- Do only the tasks the owner asked for or named. Never pick a task yourself. A batch
  holds only the tasks the owner named in the «yes».
- Never merge a pull request and never push `main`, `dev` or tags.
- Never weaken the acceptance script after the run to accept a result.
- Decisions that may deserve an ADR go to the report as ADR candidates
  (`.claude/rules/adr-discipline.md`).
