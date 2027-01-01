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

Tell the owner the chosen path in one sentence. The owner can change it.

## Runner path

1. **Clarify.** Ask only what cannot be decided without the owner. Take the rest by
   the option you would recommend and list it in step 6.
2. **Card.** Write the card `<TASKS_DIR>/<slug>.md` or complete it. State the
   request and the decisions of the owner in your own words, each decision with its
   date. Never quote the messages of the owner. Name what must change, what must
   stay, and what is out of scope. Leave the card uncommitted on the integration
   branch: the runner takes it as the first commit of the task branch.
   - A task that changes a public contract (an API, a file format, a schema) lists
     the old calls under what must stay: the agent keeps them working from the
     first attempt.
   - A threshold of the acceptance (time, size, count) comes from the owner. When
     the request names none, ask the owner for a number before step 3 and write
     the answer into the card. Never set a threshold yourself.
   - The card holds the estimate of the task, see «Size of the task».
   - The card holds `## Simplicity` by `.claude/rules/simplicity.md`. A stop signal
     of the rule goes to the owner before step 3.
   - A task that reads or writes data as a list (files, rows, users) names the
     working volume from `<PRODUCT_FILE>`. The acceptance measures the time on this
     volume with a margin of 2 times, on synthetic data that a script of the project
     builds. The card names the conditions of the measurement: the worst of 3
     measurements, the data and the role as in the product. The agent measures in
     the same conditions. When `<PRODUCT_FILE>` names no volume, ask the owner in
     step 1.
   - Findings of a previous run go into the card without words about the time limit
     or the timeout. Never ask the agent to hurry. A task that does not fit
     `RUNNER_TIMEOUT` is split (see «Size of the task»), or the limit is raised after
     the owner's «yes».
3. **Acceptance script.** Write `<TASKS_DIR>/<slug>.accept.sh` by the rules below.
   Run it on the current code: it must fail, and fail on the points the task is for.
4. **Second opinion.** Start one fresh agent with the `Agent` tool:
   `subagent_type: general-purpose`, never `fork`. It edits nothing in the repository
   and may build variants in a temporary copy outside it. Two steps:
   - it gets the card only and lists its own checks, and names what in the card is
     too much or a workaround by `.claude/rules/simplicity.md`;
   - then it reads the script and names gaps: a missing check, a wrong check, a bad
     solution the script accepts.
5. **Fix.** Verify each finding: confirmed or rejected, one sentence why. Fix the
   script. Run it again on the current code: it must fail. Compare the task with its
   estimate: a task that grew more than twice stops here, see «Size of the task».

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
   statement of the request. A batch gets one «yes» for all its tasks and one pull
   request at the end, see «Batch».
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
     card», «Not run», «Decided without you», ADR candidates and what remains for the
     owner. A deviation from the card is a question to the owner.
   - «Not run» holds a step of the chain or a required command of the project: do
     not ask for a merge. Run the command of the project on the task branch first.
     A missing call of `/polish` or `/code-review` makes the run `incomplete`, not
     `finished`; a missing `/check-plan` needs a new run of the agent.
   - Each flaky test of the report gets a card named after the test.
   - A risk without steps, expected and actual behaviour: check it yourself, or do
     not pass it on.
   - Explain each item of `changed_tests` of the result by the card. An item without
     a basis in the card is a question to the owner.
9. **Keep the checks.** The acceptance outlives the task: otherwise the project checks
   only the current task and misses regressions in the old ones. When the run is
   `finished`, read the copy of the script: `accept.sh` in the folder of the run,
   next to its `result.json`. An `--accept-only` run has no `log`; its folder holds
   the copy. On the task branch, before the owner merges, turn each check into a
   permanent one:
   - the logic of the code – a test of the project in its own framework, so the
     project check (`RUNNER_CHECK`) runs it on every task;
   - behaviour that shows only on a running application – a file in `run/checks/`,
     if the project has it (`/rehearsal`): every rehearsal runs all of them;
   - a `[new]` check the tests of the agent already cover – skip it and name it in
     the report. A `[keep]` check always becomes permanent: the next agent may
     rewrite the tests of the agent.

   With `KEPT_CHECKS` in `.claude/workflow.conf`, the permanent checks go there: the
   runner refuses a run whose agent changed them. Run the full project check
   (`RUNNER_CHECK`) in one run with the new tests inside it, not the new tests alone:
   a new test may break other tests of the suite. Then commit `test: keep the
   acceptance of <slug>` with `Task: <slug>`. In `MERGE_MODE=pr` push the task
   branch: the pull request updates. Uncommitted changes without a task go into the
   same push, each change as a commit of its own (`.claude/rules/branching.md`, «No
   direct commits in `pr`»). Two levels stay apart: the project check is fast and
   runs on every task; the full `run/checks/` runs in a rehearsal before a rollout.
10. **Report.** Status, the pull request link, the decisions of the agent, your
    review, the kept checks, the use of the limits (`rate_limit`), the version the
    owner chose and the deferred cards, if the task grew. The new and changed tests
    of behaviour (the kept checks) go in plain words, one line per test: the owner
    reads this list instead of the code of the tests. In `MERGE_MODE=pr` ask for a
    merge only after a green pipeline of the pull request that you saw yourself; if
    you cannot see the pipeline, say so and do not ask for a merge. Then:
    - `MERGE_MODE=pr`: start `.claude/scripts/workflow.sh watch-merge <branch>
      <target>` in the background. On `MERGED` run the command from `next` and report.
    - `MERGE_MODE=local`: the command in `next` merges the branch. Run it only after
      the owner agrees.

If the run fails, name the status, the `reason` and the options. The log and the
sandbox are in `~/.cache/workflow-runner/`. A repeated run of the agent goes by «Run
limits» below.

The runner keeps the work of a failed agent run itself: `attempt` of the result names
the local branch `attempt/<slug>-<n>` and the file `attempt.diff`, if a hook of the
owner refused the commit. Name them to the owner. Write what the attempt found into
the card. Within «Run limits» choose one of three paths yourself and name the choice
to the owner; beyond the limits the owner chooses:

- the attempt passes the acceptance (read the diff of the attempt against the
  script): deliver it without the agent,
  `runner.py <slug> --accept-only --base attempt/<slug>-<n>`. The runner commits the
  closing commit itself. The run counts as an `--accept-only` run in «Run limits».
  Deliver this way only an attempt whose `run.jsonl` shows the calls of `polish`
  and `code-review` (`--accept-only` does not check them); otherwise run the agent
  from it;
- the attempt needs more work: a run of the agent from it,
  `runner.py <slug> --base attempt/<slug>-<n>`;
- from scratch: a run of the agent from the integration branch.

Never commit in the sandbox of the runner or on the branch of the attempt, and never
bypass hooks: the runner delivers only the attempt as it saved it.

### After `check-failed`

Read the diff and the log of the failed check first: the script may be wrong, not the
code. The sandbox of the run stays and holds the finished branch. Before you call the
failure real, see what the check saw: the element it counted, the response it got.

- The code is wrong: report it. A new run of the agent goes by «Run limits».
  The branch of the attempt holds the same finished branch: a repeat may start from
  it with `--base`.
- The failed check shows a change of behaviour (a kept call returns an error, a
  public contract changed): the owner decides whether the change stays. Never adapt
  the script to it.
- The script is wrong: fix only the clear mistake of the script, never the kept
  checks or the calls of the script to fit the result. Start a second opinion on the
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

Limits count per task:

- runs of the agent: 2 without a new «yes» of the owner – the first and one repeat
  for a real defect of the code, the card names what was wrong; the third needs the
  owner's «yes»;
- `--accept-only` runs, with or without `--base attempt/...`: 3 without a new «yes»,
  each after the second opinion on its fix; the fourth needs the owner's «yes».

A run lost by your own mistake (started before the second opinion) does not count;
the report names it on a separate line. At the limit, set `waits:` on the card, say
why the attempts failed, and propose: rewrite the card, split the task, or drop it.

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

A batch is a list of tasks the owner named for one go: a night queue. The owner gives
one «yes» to the whole list in step 6, and in the morning gets one pull request. A
single task without a batch goes as above: its own pull request.

Steps 1–6 go for each task of the batch before the first run. Step 6 shows all the
tasks in one message and asks one question. The batch has a name: the branch of the
batch is `feature/<batch-name>`.

1. **Chain.** The tasks run one after another, also the independent ones: the agent
   of the task solves a conflict with the earlier tasks, not you at the end. Order by
   `depends`, then by `priority`. The first task starts from the integration branch,
   each next one from the branch of the last accepted task:

   ```bash
   python3 .claude/scripts/runner.py <slug> --no-pr
   python3 .claude/scripts/runner.py <next-slug> --base feature/<slug> --no-pr
   ```

   With `--no-pr` the runner pushes the task branch with `MERGE_MODE=pr` and opens no
   pull request; `next` of the result is `null`. The `/close` of the sandbox has
   deleted the card with `Closes-Task: <slug>`, so the branch of the batch carries
   the trailers of all accepted tasks. Every run of a batch task carries `--no-pr`:
   also a repeat from an attempt and `--accept-only` after `check-failed`.
2. **Review and keep the checks.** Steps 8 and 9 go for each task as usual, before
   the next task starts: the commit with the kept checks goes on the task branch and
   is pushed, so the next task starts from it. Do not open a pull request of the task
   and do not wait for a merge.
3. **A task not accepted.** The next task starts from the last accepted branch. Skip
   the tasks whose `depends` names a task not accepted. Do not stop the queue; name
   the skipped tasks in the final report. A repeat goes by «Run limits».
4. **A decision of the owner.** When a task needs the owner (the acceptance failed
   because of a change of behaviour or of a contract), do not deliver its branch and
   do not change the script. Set `waits: owner's decision: <question>` on its card,
   take the next independent task and put the question into the final report. The
   owner answers all the questions of the batch at once. Do not wait for the owner.
   When no independent task is left, send the owner the questions by a push
   notification, if the session has one.
5. **Batch branch.** After the last task create `feature/<batch-name>` from the last
   accepted branch. Run the full project checks there. Then follow steps 1–6 of
   `.claude/skills/close/SKILL.md`: no card on this branch, so step 3 is skipped. The
   description of the pull request lists the tasks of the batch, each with its slug
   and title, the skipped tasks and the questions. It asks to keep every
   `Closes-Task:` line in a squash merge: otherwise `workflow.sh done` misses tasks.
6. **After the merge.** One watcher for the batch branch:
   `.claude/scripts/workflow.sh watch-merge feature/<batch-name> <target>`. On
   `MERGED` run `workflow.sh finish-merge feature/<batch-name> <target>`: it also
   deletes the branches of the tasks of the batch, here and on `origin`, when the
   batch branch holds them. Check that `workflow.sh done` shows every task of the
   batch.

With `MERGE_MODE=local` the chain is the same, and nothing is pushed. In step 5 the
steps of `/close` merge the batch branch into the target: run them only after the
owner agrees, as in step 10. Then delete the branch `feature/<slug>` of each accepted
task with `git branch -D` when `git cherry <target> feature/<slug>` prints no line
with `+`, and its attempts `attempt/<slug>-<n>` by the command of
step 5 of `/close`.

Your own work by hand during the queue (documents, cards) that blocks no task waits
uncommitted and goes into the batch branch in step 5, each change as a commit of its
own. Never a separate pull request in the middle of the queue: it moves the
integration branch, and the task branches would need a rebase.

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
- Calibrate each `[new]` check where similar behaviour exists: on the base (a menu
  opened by the mouse counts one menu) and on the last attempt of the agent, if
  there is one (the sandbox of a failed run). A check that passes only on the base
  may break only on a correct solution.
- No dates next to the day of the run: a fixed date in the past or a faked clock.
- Wait for a state by polling with a time limit, never by a fixed pause.
- Remove temporary files by an explicit path, never by a path built from variables.
- A check of a web page proves the page itself, not a response of the server: a dev
  server (Vite) answers 200 with `index.html` on any path, and a login screen may
  have the same title as the page behind it. Check an element that only the target
  page has. A cookie with `path=/api` is not in `context.cookies(BASE)` of
  Playwright: ask for the cookies of the URL under that path.
- A command that exits non-zero by design (usage, a refusal, an expected error): the
  check keeps its output and checks the output, never the exit code of a pipeline.
  With `set -o pipefail`, `cmd 2>&1 | grep -q text` fails on the code of `cmd` even
  when `grep` finds the text. A check that expects a refusal checks both the exit
  code and the text of the refusal.
- Never rerun a test to get through (`a || a`): a test that passes on a rerun is
  flaky, and it gets a card named after the test.
- The agent does not see the script: the card holds neither its text nor its path.
- The script decides "passed or not". Never call a failed task done.
- A kept check changes or goes away only when an ADR cancels the behaviour. A failing
  kept check is a regression until the cause is found in the code.

## CI and the project check

Before the first task of a project, compare its CI (`.gitlab-ci.yml`,
`.github/workflows/`) with `RUNNER_CHECK` and `run/checks/`. Name to the owner each CI
job that can run on this machine and is in neither. The project pins the version of
the language as in the CI image (`.python-version`, `.nvmrc`, `go.mod`); name a
missing pin. A job only CI runs fails the pull request after the runner accepted it.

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

The `SessionStart` hook of `.claude/settings.json` brings the file back after
compaction and after `/clear`, so the session goes on without asking the owner again.
The hook gives at most 10 000 characters and cuts the rest from the end of the file.
A cut file ends with the mark `[handoff truncated: …]`: read the whole file and
rewrite it by this section before other work.

## By hand path

1. Write or complete the card as in step 2 of the runner path. One fresh agent
   (`Agent`, `general-purpose`) reads the card and `.claude/rules/simplicity.md` and
   names what is too much or a workaround. Verify each finding as in step 5.
2. Create `feature/<slug>` from the integration branch and make the change.
3. Run the project checks for the touched parts.
4. Show the owner the diff in plain words, the key text quoted. End with the question.
5. After an explicit «yes»: commit by `.claude/skills/commit/SKILL.md` and close by
   `.claude/skills/close/SKILL.md`. The «yes» covers this task only.

A by hand task gets no acceptance script, and its only second opinion is the
simplicity check of step 1: the owner reads the result.

## Incident on production

A question of the owner about an error on production («what is happening?», a
screenshot) permits reading only. It is not a task and not a permission to change or
load production.

1. Before the first command, tell the owner what you will read and where.
2. Without a separate «yes»: logs, the status of containers and services, the version
   of migrations, row counts, `EXPLAIN` without `ANALYZE`, database settings.
3. Only after the owner's «yes»: a heavy query, a measurement under load, `EXPLAIN
   ANALYZE` on a large table, any write, a restart of a service. By default a
   measurement runs on a copy of the data or on synthetic data of the same volume.
4. The content of customer data (names, titles, texts) never goes into the chat or the
   report: only counts and identifiers.
5. Connect with the production host and the read-only role from `.claude/stand.md`,
   section «Production access». Do not use `sudo` or the owner role of the database.
   If the file names no read-only role, tell the owner before the first command.
6. The report of the incident lists every command run on production, in order.
7. A fix is a task: a card and the runner path.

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
