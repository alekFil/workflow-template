# WORKFLOW.md – Claude Code Quick Reference

This file is a quick reference for the project owner. Instructions for Claude Code –
`CLAUDE.md`; skills – `.claude/skills/<name>/SKILL.md`; rules – `.claude/rules/`;
settings – `.claude/workflow.conf`.

## Initial setup

After deploying the template, fill in the placeholders of `CLAUDE.md` and
`.context/blueprint.md` before the first session. Ask Claude: "Fill in the
placeholders of CLAUDE.md and .context/blueprint.md from the code of the project".
Claude takes the stack, the commands, the components and the main flow from the code;
in the `own-oss` and `contribution` profiles – from the code in `code/`.

| Placeholder                                     | File                                                    | Purpose                                   | Example                                                                                            |
| ----------------------------------------------- | ------------------------------------------------------- | ----------------------------------------- | -------------------------------------------------------------------------------------------------- |
| `{PROJECT_NAME}`                                | `CLAUDE.md`, `docs/product.md`, `.context/blueprint.md` | Project name in headings                  | `payment-service`                                                                                  |
| `{COMMUNICATION_LANGUAGE}`                      | `CLAUDE.md`                                             | Language Claude uses in chat              | `English`                                                                                          |
| `{CONTEXT_LANGUAGE}`                            | `CLAUDE.md`                                             | Language of `.context/` and `docs/`       | `Russian`                                                                                          |
| `{CODE_COMMENTS_LANGUAGE}`                      | `CLAUDE.md`                                             | Language for code comments                | `English`                                                                                          |
| `{PROJECT_DESCRIPTION}`                         | `CLAUDE.md`                                             | One sentence: what the product is         | `REST API for task tracking.`                                                                      |
| `{REPO_URL}`                                    | `CLAUDE.md`                                             | Repository URL                            | `https://github.com/org/payment-service`                                                           |
| `{LAYER_*}` / `{TECH_*}`                        | `CLAUDE.md`                                             | Stack table rows                          | `Backend` / `FastAPI`                                                                              |
| `{ARCHITECTURE_RULES}`                          | `CLAUDE.md`                                             | Key constraints Claude must follow        | `Business logic not in routers.`                                                                   |
| `{STATE_STORAGE}`                               | `CLAUDE.md`                                             | Where application state lives             | `Redis`                                                                                            |
| `{RUNTIME_SETUP}`                               | `CLAUDE.md`                                             | Dev commands: install, run, test          | `uv sync` / `uv run pytest`; no `pyproject.toml`: `uv venv` / `uv pip install -r requirements.txt` |
| `{CODE_CONVENTIONS}`                            | `CLAUDE.md`                                             | Style and naming rules, commit format     | `Type hints everywhere.`                                                                           |
| `{PROJECT_LAYOUT}`                              | `CLAUDE.md`                                             | Project-specific components (logical map) | `` `src/` – source ``                                                                              |
| Purpose, users, principles, non-goals, boundary | `docs/product.md`                                       | What the product is and is not            | See inline guidance                                                                                |
| `{COMPONENT_*}`, `{MAIN_FLOW}`                  | `.context/blueprint.md`                                 | Components and the main data flow         | See inline guidance                                                                                |

Also worth setting up early:

- `docs/product.md` – especially **Non-goals**: Claude checks every task against
  them and stops before crossing the product boundary.
- First task cards: `/task <title>` for each.
- `.claude/rules/` – add `.md` files for project-specific rules: Claude Code loads
  them while writing, `/polish` checks the diff against them. The format –
  `.claude/skills/polish/rules-format.md`. `no-dead-code.md` is a starter example:
  remove it when you have your own rules. The other files are workflow and text
  rules of the template: keep them.
- Changes of the workflow itself go into `.claude/rules/project-workflow.md`, not
  into the skills and rules of the template: an update of the template replaces
  those.

## Commands

Type `/command` in the Claude Code prompt. Skills that change git state or decisions
run only when you type them; the rest Claude may also start on a matching request.

| Command          | Arguments                             | What happens                                                                                                                          |
| ---------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `/task`          | `[title]` or `reject <slug> <reason>` | Add a task card to `.context/tasks/`, or reject one with a reason                                                                     |
| `/next`          | `[head N]` or `[slug]`                | Suggest the next task card and open it for discussion                                                                                 |
| `/roadmap`       | `[note]`                              | Show all cards by milestone with order and dependencies, groom the queue                                                              |
| `/architect`     | `[topic]`                             | Discuss architecture → write the plan into the task card                                                                              |
| `/check-plan`    | `[slug]`                              | A fresh agent rechecks the plan of a card; Claude verifies each finding                                                               |
| `/record`        | `[decision]`                          | Record an ADR in `docs/decisions/` – only you start it                                                                                |
| `/dev`           | `[note]`                              | Implement the plan of the current card on its branch                                                                                  |
| `/lead`          | `[request]` or `[slug]`               | From your words to a pull request: card, acceptance script, second opinion, your «yes», runner, review                                |
| `/go`            | `[task]` or `next N`                  | After the discussion: plan, `/check-plan`, code, polish, verify with `/code-review`, commit, close – without stops                    |
| `/polish`        | `[path]`, `--staged` or `--all`       | Clean up generated code – built-in `simplify` + rules from `.claude/rules/`                                                           |
| `/commit`        | `[--force] [what to include]`         | Show diff → wait for confirmation (`--force` – no wait) → commit; with `pr` a change without a task goes to the context branch        |
| `/close`         | `[<branch>] [--force]`                | Delete the card, then merge the branch, or open a pull request and finish after its merge; `<branch>` – close it from another branch  |
| `/report`        |                                       | Write `.context/status.md` (not committed)                                                                                            |
| `/sync`          |                                       | Compare code with documentation, suggest edits                                                                                        |
| `/summary`       | `[note]`                              | After a task or release: report, sync, commit, close – without stops                                                                  |
| `/retro`         |                                       | Metrics of the period on one screen: commits without code, cards, actions of the last retro, runner runs → task cards                 |
| `/run-script`    | `[step]`                              | Write `run/run_<os>.sh` for a step on another machine: preflight, checks with expected values, logs; you run it, Claude reads the log |
| `/rehearsal`     | `[release]`                           | Rollout rehearsal on the dev stand: production state → base → runbook files → regression → all `run/checks/` → rollback               |
| `/organize`      |                                       | Discuss and edit the workflow itself: `CLAUDE.md`, `.claude/rules/project-workflow.md`                                                |
| `/writing-style` |                                       | Russian prose style – only when you ask for it                                                                                        |

Helper script:

```bash
.claude/scripts/workflow.sh tasks       # open task cards
.claude/scripts/workflow.sh roadmap     # open task cards by milestone
.claude/scripts/workflow.sh done        # closed tasks from git history
.claude/scripts/workflow.sh adr-index   # regenerate docs/decisions/README.md
.claude/scripts/workflow.sh bootstrap   # devmeta: clone code/, install the leak guard
.claude/scripts/workflow.sh finish-merge <branch> <target>   # after a merge: update target, delete branch, attempts, task branches of a batch
.claude/scripts/workflow.sh update [--yes]   # update the workflow files from the template
.claude/scripts/workflow.sh context-branch   # pr: the context branch of the next change without a task
.claude/scripts/workflow.sh context-commit -m <subject> -- <path>...   # pr: commit the paths into the context branch
```

## Branches

Set at install in `.claude/workflow.conf` (`.claude/rules/branching.md`):

```text
BRANCH_MODEL=trunk               BRANCH_MODEL=dev
main                             main          ← releases (dev → main by you)
  └── feature/<slug>               └── dev     ← integration
                                         ├── feature/<slug>
                                         └── hotfix/<slug> → main
```

- `MERGE_MODE=local` – `/close` rebases and merges with `--ff-only` on your machine.
- `MERGE_MODE=pr` – `/close` pushes the task branch and opens a pull request (a merge
  request on GitLab). You merge it on the hosting. While the session is open, Claude
  checks every 15 seconds, then updates the local `main` or `dev` and deletes the task
  branch. If the session was closed, run `/close` on the task branch again.

GitHub or GitLab is taken from the address of `origin`; for a self-hosted server with a
neutral domain set `HOSTING` in `.claude/workflow.conf`. Without `gh`, on GitHub you
open the pull request by a link from Claude.

With `pr`, Claude does not commit to `main` or `dev`. A change without a task card
(cards for later, `/roadmap`, discussions, summaries, ADRs, a fix without a card) goes
to the context branch `feature/context-<date>`: one branch for the changes of one or
several days. `/commit` puts the change there: from the integration branch (`main`, or
`dev` in the dev model) you move to the context branch, from a task branch you stay
where you are. `/commit` never pushes.
`/close` on the context branch, or `/close feature/context-<date>` from another branch,
pushes it and opens one pull request; a repeated `/close` updates it. After the merge
the next change starts a new context branch. With `local`, changes without a task go
straight to `main` or `dev`.

Claude never pushes `main`, `dev` or tags and never merges `dev` → `main`.

## Runner

The runner does one task card without you: it runs `/go` in a sandbox, checks the
result and brings back the branch `feature/<slug>`. With `MERGE_MODE=pr` it also opens
a pull request, unless `--no-pr` is given. It never merges.

```bash
python3 .claude/scripts/runner.py <slug>
```

You can also ask Claude to start it for a task you name: `/lead` prepares the run. It
needs Python 3.9 or newer, `PROFILE=project` and the workflow files in git.

With `LEAD=auto` in `.claude/workflow.conf` Claude takes every request in plain words
through `/lead`. The default `manual` keeps the classic path: `/lead` runs only when
you type it.

Before the run:

1. Set `RUNNER_CHECK` in `.claude/workflow.conf`, for example `'pytest -q'`, and commit
   it. Or write `.context/tasks/<slug>.accept.sh`, a script that fails now and passes
   when the task is done. Ask Claude to write it and to list the checks in plain words.
   After the second opinion on the script, mark it:
   `.claude/scripts/workflow.sh accept-ok <slug>`.
2. Switch to `main` or `dev`. A branch `feature/<slug>` may exist if it holds only the
   card with its plan. With `--base` it must also contain the base.

The result is JSON: `status`, `base`, `pull_request`, `report` of the agent,
`next`, the command that finishes the task after the merge, `attempt`, the work
of a run that delivered nothing, `changed_tests`, see «Kept checks» below, and
`tokens`.

`tokens` counts the tokens of the agent with its subagents: `input`, `cache_write`,
`cache_read`, `output`. `source` names the origin of the numbers:

- `result` – the last final event of the agent. If the agent worked on after it and
  then stopped, for example by `timeout`, that work is not counted;
- `log` – the agent gave no totals, for example after `timeout`. The runner adds up the
  messages of `run.jsonl`. `output` is then less than the real number.

`tokens` is `null` if no agent worked: `--accept-only`, or a stop before the agent.

### Steps of `/go`

The runner checks that the agent ran `/polish` and `/code-review`. A step counts
when `run.jsonl` of the run has a call of the tool `Skill` with the input `skill`
equal to `polish` or `code-review`; the input may also hold `args`. Only the exact
name counts: `template:polish` or `polish-lite` does not.

- The checks after the run pass, and a step has no call – the status is
  `incomplete`, `reason` names the missing steps.
- The runner then delivers nothing: no task branch, no push, no pull request. The
  work stays in `attempt/<slug>-<n>` and the sandbox stays, as after `check-failed`.
- A failed check gives `check-failed`, the steps are not looked at.
- `--accept-only` starts no agent and does not look for the steps. Deliver the run
  with `--accept-only` or with `--accept-only --base attempt/<slug>-<n>`, then do
  the missing step on the task branch: its commits go to the pull request.

### Kept checks

A test of behaviour comes from your words: after the acceptance `/lead` keeps the
checks of the script as tests of the project. Only you decide to change them. List
them in `KEPT_CHECKS` of `.claude/workflow.conf`: paths relative to `CODE_DIR`, files
or folders, separated by spaces. Empty or no key – no protection.

```bash
KEPT_CHECKS='tests/behaviour run/checks'
```

- The runner takes the key from the base commit: the agent cannot change it.
- If the task branch changes, deletes or renames a file of the base under
  `KEPT_CHECKS`, the status is `kept-check-changed` and `reason` names the files. The
  runner checks this before the checks after the run.
- The runner then delivers nothing: no task branch, no push, no pull request. The
  work stays in `attempt/<slug>-<n>` and the sandbox stays. The rule holds for
  `--accept-only` too.
- New files under `KEPT_CHECKS` are allowed. Your own commit in the base before the
  run does not stop the run.

`changed_tests` of every result lists the test files of the base that the branch
changed, each as `{"file": "<path>", "change": "<change>"}`:

- `deleted` – the branch deleted or renamed the file;
- `assertions` – the branch removed or changed a line with `assert` or `expect`.

A test file is `test_*.py`, `*_test.py`, `*_test.go`, `*.test.<ext>`, `*.spec.<ext>`
or any file in a folder `tests/`, `test/` or `__tests__/`. New test files and added
lines are not listed. The list is empty by default.

### Acceptance script

The script prints one check line per check, on stdout or stderr:

```text
FAIL [new] the field «Student name» fits one line
OK [keep] frontend tests
```

- A check line starts with `OK` or `FAIL`, then a space, the marker `[new]` or
  `[keep]`, a space and the text of the check. The runner reads no other lines.
- `[new]` – must appear: it fails before the run and passes after it.
- `[keep]` – must stay: it passes before and after the run.
- Before the run a script with check lines must fail at least one `[new]` line, fail
  no `[keep]` line and exit with a code other than 0. Otherwise the status is
  `accept-broken` and the agent does not start; `reason` names the failed `[keep]`
  lines or says that no `[new]` line failed.
- After the run the script passes only with exit code 0 and no `FAIL` line.
- `failed` of the check `task` in the result lists the texts of the failed lines:
  `{"before": {"new": [...], "keep": [...]}, "after": ...}`. A stage that did not
  run is `null`; for a script without check lines `failed` is `null`.
- A script without check lines is judged by its exit code alone.

`workflow.sh accept-ok <slug>` writes `.context/tasks/<slug>.accept.ok` with the
SHA-256 of the script. The runner starts the agent, and `--accept-only` checks the
script, only when the mark matches the script. No mark, or a script changed after the
mark – `accept-unreviewed`. After `finished` the runner removes the mark with the
script. A run with only `RUNNER_CHECK` needs no mark.

### Base of the task

The task starts from the integration branch, `main` or `dev`. `--base` names another
branch: the branch of a task that is not merged yet, or an attempt `attempt/*`.

```bash
python3 .claude/scripts/runner.py session-tab-copies --base feature/session-tabs
```

- In the sandbox the integration branch points to the base. The agent gets the
  changes of the base, and the checks before the run take the base.
- With `MERGE_MODE=pr` the runner looks for the branch on `origin` first, then here;
  with `local` only here. No branch – `error` before the agent starts.
- `--base` takes only a branch name. A tag, a commit or a value that starts with `-`
  is refused.
- A base on `origin` is the target of the pull request: a pull request on top of a
  pull request. Merge the base first, then the task: the hosting moves the pull
  request of the task to the integration branch, and `next` names that branch as the
  target. A base only here gives a pull request to the integration branch with the
  commits of the base.
- With `local` the command in `next` merges the task branch with the commits of the
  base into the integration branch. When the base does not contain the integration
  branch, `notes` says so: rebase the task branch onto it first.
- `commits` lists only the commits of the task. `base` names the base; without
  `--base` – the integration branch.
- A card of `depends` counts as closed when the base has no such card. When the base
  has no card of the task, the runner takes it from the integration branch or from
  the working copy.
- The runner does not change or push the base branch.

### Without a pull request

`--no-pr` pushes the task branch to `origin` with `MERGE_MODE=pr`, but opens no pull
request. `/lead` uses it for a batch: each task of the batch starts from the branch of
the previous one, and one pull request of the batch branch comes at the end.

```bash
python3 .claude/scripts/runner.py session-tab-copies --base feature/session-tabs --no-pr
```

- GitLab gets the push without the options `merge_request.*`; `gh pr create` does not
  run.
- `pull_request` and `next` of the result are `null`; `no_pr` is `true`. The pull
  request of the batch branch finishes the task: after its merge
  `workflow.sh finish-merge <batch-branch> <target>` deletes the branches of the
  tasks of the batch, here and on `origin`, when the batch branch holds them.
- The key works with `--base` and with `--accept-only`.
- With `MERGE_MODE=local` the runner pushes nothing, and the key changes nothing.

### Acceptance only

After `check-failed` and `incomplete` the sandbox of the run stays. When the code of the
agent is right and the acceptance script is wrong, fix the script, mark it with
`accept-ok` after the second opinion on the fix, and check the same branch again,
without a new agent:

```bash
python3 .claude/scripts/runner.py <slug> --accept-only
```

- The runner takes the finished task branch from the sandbox of the last run of the
  task: a run of the agent or an earlier `--accept-only` run. No sandbox, or the task
  in it is not closed – `error`.
- The checks before run on the base of that run of the agent, not on the current
  integration branch: the commit `base_commit` of its `result.json`. A script that
  passes there is refused, as in a normal run. `base` names the same base; `--base`
  takes only an attempt of the task, see «Deliver the attempt» below. A run without
  `base_commit` (an older runner) needs a new run of the agent.
- The checks after run on the last commit of the task branch. The runner adds no
  commits and does not start or log in `claude`.
- When the checks pass, the delivery is the same as in a normal run. The copy of the
  script lies next to `result.json`, the sandbox of the earlier run is removed. On
  `check-failed` the sandbox stays for the next fix.
- `mode` in the result: `agent` for a normal run, `accept-only` for this one.

### Attempt

A run of the agent that delivers nothing keeps the work of the agent in a local branch
`attempt/<slug>-<n>`. This happens after `timeout`, `stopped`, `limit`, `check-failed`,
`incomplete`, `error` and a stop signal. A run where the agent did not start leaves no
attempt.

- The branch holds the commits of the task branch of the sandbox and one commit
  `chore: attempt <n> of <slug>` with the uncommitted files, new files too. Files of
  `.gitignore` stay out. No work – no branch.
- `<n>` is the next free number among the local branches `attempt/<slug>-*`. An older
  attempt does not change. The runner does not push the branch.
- The attempts live while the task is open. When the task closes, `/close` deletes
  the local branches `attempt/<slug>-<n>` of its slug: after the local merge, or by
  `workflow.sh finish-merge` after the merge of the pull request. For a batch branch
  `finish-merge` takes the slugs of all its `Closes-Task:` lines. Attempts of other
  tasks stay, also of a slug that starts with this one: `attempt/<slug>-bar-1`.
- The commit runs your hooks: `core.hooksPath` or `.git/hooks` of your repository.
  The hooks, settings and attributes the agent left in the sandbox do not run. With
  `docker` your hooks run in a container of the run, as the checks do. The author is
  your git identity.
- If a hook refuses the commit, the runner writes the uncommitted work to
  `attempt.diff` next to `result.json`. The branch then holds only the commits of the
  agent. The runner never commits past a hook.
- `attempt` in the result: `null` or `{"branch": ..., "diff": ..., "commit": ...}`,
  each `null` when it is missing. `commit` is the commit of the branch as the run
  saved it.

Go on from the attempt with `--base`:

```bash
python3 .claude/scripts/runner.py <slug> --base attempt/<slug>-1
```

The checks before the run take the attempt as the base. If no `[new]` line fails
there, the run stops with `accept-broken` before the agent: start from scratch then.
After `check-failed` with a wrong script, use `--accept-only`: the attempt repeats the
branch of the sandbox.

### Deliver the attempt

The work of the attempt may already pass the acceptance: the run stopped on the time
limit before `/close`, or ended with `incomplete`. Deliver the attempt without the
agent:

```bash
python3 .claude/scripts/runner.py <slug> --accept-only --base attempt/<slug>-1
```

- The runner does not start or log in `claude`.
- The checks before run on `base_commit` of the run that saved the attempt, also
  after the integration branch moved on. `base` of the result names the base of that
  run, `from_attempt` names the attempt.
  With `MERGE_MODE=local` and a moved integration branch, a note in `notes` asks to
  rebase the task branch before the command of `next`.
- The runner commits `chore: close task <slug>` on top of the attempt: it deletes the
  card and adds the trailer `Closes-Task: <slug>`, and `Milestone: <value>` if the
  card has `milestone`. The commit runs your hooks, as the commit of the attempt
  does. The author is your git identity. A refused commit – `error`.
- An attempt without the card, where the agent closed the task, gets no closing
  commit: the runner delivers the commit of the attempt as it is. The commit that
  deletes the card must carry `Closes-Task: <slug>`, otherwise – `error`.
- The checks after run on the closing commit, or on the attempt of a closed task. When
  they pass, the delivery is the same as in a normal run, `--no-pr` too. The sandbox of
  the run of the attempt is removed.
- On `check-failed` the runner creates no task branch and pushes nothing.
- The runner delivers only the commit `attempt.commit` of the run. A branch moved by
  hand, or a run of an older runner without `commit` – `error`. Commits you add after
  the missing step of `incomplete` go to the pull request after the delivery.
- The branch of the attempt does not change; `/close` and `finish-merge` delete it as
  usual. `--base` with `--accept-only` takes only `attempt/<slug>-<n>` of the same
  task; any other branch is refused with exit code 2.
- `mode` in the result is `accept-only`.

The acceptance outlives the task. After the review `/lead` turns the checks of
`accept.sh` into tests of the project, or into files of `run/checks/` for behaviour
on a running application, and pushes them to the same pull request. The project
check runs the tests on every task; a rehearsal runs all of `run/checks/`.

| Status               | Meaning                                                            |
| -------------------- | ------------------------------------------------------------------ |
| `finished`           | The task is done and the checks pass                               |
| `check-failed`       | The agent finished, but a check fails                              |
| `incomplete`         | The checks pass, but `/polish` or `/code-review` has no call       |
| `kept-check-changed` | The branch changes a file of `KEPT_CHECKS` in the base             |
| `accept-broken`      | The script fails a `[keep]` line or no `[new]` line before the run |
| `accept-unreviewed`  | The script has no `accept-ok` mark or changed after it             |
| `stopped`            | The agent or you stopped the run                                   |
| `timeout`            | No result within `RUNNER_TIMEOUT` minutes                          |
| `limit`              | The subscription limit is used up                                  |
| `error`              | The run could not start or deliver, see `reason`                   |

Logs are in `~/.cache/workflow-runner/`. After a failure the sandbox stays there too.

The run uses your Claude subscription and refuses to start with `ANTHROPIC_API_KEY`.

### Isolation

`RUNNER_ISOLATION` in `.claude/workflow.conf` sets where the agent and the checks run.

| Value    | Where                                                                      |
| -------- | -------------------------------------------------------------------------- |
| `none`   | A separate clone, as your user: the agent sees your files, keys and logins |
| `docker` | Containers that see only the clones of the run                             |

With `docker` your home directory, SSH keys, `gh` login, Docker socket and environment
variables stay outside. Files of the container belong to your user. Access to Docker
equals root access: give it to the runner on purpose.

With `docker` use git 2.41 or newer on the host. An older git takes the attributes of
the branch of the agent, and they may run filters of your git config. The runner then
works on and puts a warning into `notes`.

The agent logs in with a token of your subscription:

1. Run `claude setup-token` and copy the token.
2. Save it to `~/.config/workflow-runner/claude-token` and run `chmod 600` on the file.
   Or set the variable `CLAUDE_CODE_OAUTH_TOKEN`: it wins over the file.

The token goes only into the container of the agent, not into the checks, the image or
the log. The runner stops with `error` without the token or without Docker.

The runner builds the image from `.claude/runner/Dockerfile`: `claude`, git, Python
and bash. Add the packages of your project to this file, for example Node or uv. Put
files for `COPY` next to it: the directory `.claude/runner/` is the build context.

- The runner takes the directory from the base of the task, not from the working
  copy: commit an edit before the run.
- The tag is `workflow-runner:<hash>` of the directory. An edit of any file in it
  gives a new image.
- An image older than 7 days is rebuilt with `--pull --no-cache`, so `claude` and the
  packages stay current. If the rebuild fails, the run uses the old image and says so
  in `notes`.
- An update of the template replaces `.claude/runner/`. If you changed a file there,
  the update asks whether to keep it.

Set `RUNNER_IMAGE` to use a ready image instead: it needs `claude`, git, `python3` and
bash in `PATH`. Then the runner does not build or update anything.

On a timeout or a stop signal the runner removes its containers.

### Network

`RUNNER_NETWORK` in `.claude/workflow.conf` sets where containers of the run may
connect. It works with `RUNNER_ISOLATION=docker`.

| Value       | Network                                                           |
| ----------- | ----------------------------------------------------------------- |
| `allowlist` | Default. Only the hosts of the list, through the proxy of the run |
| `open`      | Any address, as on the server                                     |

With `allowlist` each run gets its own internal Docker network
`workflow-runner-<run>` without a way out. The only way out is the proxy of the run:
a container that runs `runner.py --proxy` in the image of the run. The agent, the
checks and the proxy see no other containers of the server and no services of the
server. The runner removes the proxy and the network at the end of the run, also after
a timeout or a stop signal.

`allowlist` needs Docker 26 or newer: an older Docker resolves outside names in an
internal network, and a DNS query is a way out past the proxy. With an older Docker
the runner stops with `error` before the agent starts.

The proxy lets through these hosts:

- `api.anthropic.com`;
- PyPI: `pypi.org`, `files.pythonhosted.org`;
- npm: `registry.npmjs.org`;
- the hosts of `RUNNER_ALLOW_HOSTS`.

`RUNNER_ALLOW_HOSTS` holds host names separated by spaces. `*.example.com` allows
every subdomain of `example.com`, but not `example.com` itself. The proxy refuses an
address that is not public, for example `10.0.0.5`, unless the host is in
`RUNNER_ALLOW_HOSTS`.

```bash
RUNNER_ALLOW_HOSTS='github.com *.githubusercontent.com nexus.example.com'
```

The containers get `HTTPS_PROXY` and `HTTP_PROXY` with the address of the proxy:
`claude`, git, pip, npm and uv use them. A tool that ignores these variables gets no
connection. Plain HTTP goes one request per connection, and a request with
`Transfer-Encoding: chunked` gets `400`.

The proxy answers a refused host with `403` and the text «add it to
RUNNER_ALLOW_HOSTS». The result names the refused hosts in `notes`, the full log of
the proxy is `proxy.log` in the run directory. If the task needs a refused host:

1. Add the host to `RUNNER_ALLOW_HOSTS` and commit the setting.
2. Run the task again.

An allowed host still receives what the agent sends to it. The list closes every other
address, not the hosts on it.

With `open` containers work in the Docker network `workflow-runner`. They do not see
other containers of the server, but runs that go at the same time see each other. The
agent may connect to any address.

### Corporate proxy

If the server reaches the internet only through a proxy, for example squid with a
login, set its address in the environment that starts the runner:

```bash
export HTTPS_PROXY=http://login:password@proxy.example.com:3128
export HTTP_PROXY=http://login:password@proxy.example.com:3128
export NO_PROXY=.example.com
```

- With `allowlist` the chain is: agent → proxy of the run → your proxy → internet.
  Only the proxy of the run gets the address, the login and the password. The agent
  and the checks see only the proxy of the run. The password is not in the arguments
  of `docker`, in the image, in `proxy.log` or in the result.
- A host of `NO_PROXY` goes past your proxy, straight from the proxy of the run.
- The address must have the scheme `http://` and be reachable from a container:
  `localhost` and `127.0.0.1` do not work. The login is Basic: NTLM and Kerberos are
  not supported.
- The image build gets these variables as `--build-arg`, so `curl`, `apt` and
  `install.sh` in the Dockerfile use your proxy. Docker does not keep them in the
  image.
- `FROM` and `RUNNER_IMAGE` are downloaded by the Docker daemon, not by the build. Set
  the proxy of the daemon: `HTTPS_PROXY` in the systemd service of `dockerd` or
  `proxies` in `/etc/docker/daemon.json`.
- With `open` the containers get no proxy and connect straight. Without a direct way
  out `open` does not work: use `allowlist`.

If your proxy replaces certificates, the image needs its root certificate. Put the
file next to the Dockerfile. Add these lines after the `apt-get install` step, which
installs `ca-certificates`, and before the step with `curl`:

```dockerfile
COPY corporate-ca.crt /usr/local/share/ca-certificates/corporate-ca.crt
RUN update-ca-certificates
ENV NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
```

## Leader on a server

A leader is a Claude Code session of one project that runs on a server and works
through `/lead` and the Runner. You talk to it from the Claude app with Remote Control.
Set `LEAD=auto` in `.claude/workflow.conf` of the project.

Start a leader:

```bash
tmux new -s <project> -c ~/projects/<project>
claude
```

In the session, run `/rename <project>`, then `/remote-control`. The session appears
in the Claude app under the project name.

How the leader works:

- The Runner runs in the background; the leader answers you meanwhile. While the Runner
  runs its checks, the leader runs no tests of its own: a loaded server breaks tests
  that measure time.
- Tasks you approve as a batch go into one merge request at the end. Documents and
  cards the leader writes along the way go into the same merge request.
- When a task needs your decision, the leader marks the card `waits:`, takes the next
  independent task and puts the question into its report. It does not stop the queue.
- The leader tells your refusal from a refusal of the auto mode check.

Several projects on one server share its CPU and the subscription limit. Start Runners
of different projects one at a time when their tests are heavy.

The text after `❯` on a leader screen may be a suggestion of Claude Code, not your
input. Only what you sent counts.

One more session can act as a global leader of several projects: it reads leader
screens (`tmux capture-pane -p -t <project>`), leader transcripts and Runner results
(`~/.cache/workflow-runner/`). It sends a message to a leader only when you ask.

Stop a leader: check that no Runner of the project runs, type `/exit` in the session,
then `tmux kill-session -t <project>`.

### Handoff after compaction

A long leader session loses details when Claude Code compacts its context: your
decisions, merge request numbers, the state of a batch. The leader keeps them in the
handoff file `.context/notes/handoff.md`. `.context/notes/` is not in git, so the file
never goes into a merge request. The file holds the current state, not a log: after
each task the leader rewrites it and removes what is closed.

After a compaction and after `/clear` the hook `.claude/scripts/session-handoff.py`
gives the new context two things: the `Communication:` line of `CLAUDE.md` and the
text of the handoff file, at most 10 000 characters. A longer file is cut, and a mark
at the end asks the session to rewrite it. Without the handoff file the hook adds
nothing. A new session (`startup`) and a resumed one (`resume`) do not get
the file. The hook needs `python3`; without it the session starts as usual.

The installer writes the hook into `.claude/settings.json` and sets the compaction
threshold `"autoCompactWindow": 400000` (tokens): Claude Code compacts the context
when it reaches 400 000 tokens. A fresh leader session starts at about 70 000 tokens,
so a threshold of 100 000 compacts too often. To change the threshold, edit the
value in `.claude/settings.json` of the project; `~/.claude/settings.json` sets it
for all your projects, and the project file wins. If the project had its own
`.claude/settings.json`, the installer kept its keys, added the hook and added
`autoCompactWindow` only if it was missing. The update (`workflow.sh update`) and
`install.sh --take-over` do the same. `uninstall.sh` removes the hook and the
threshold the installer added, if its value is still 400 000; your keys stay.

```json
{
  "autoCompactWindow": 400000,
  "hooks": {
    "SessionStart": [
      {
        "matcher": "compact|clear",
        "hooks": [
          {
            "type": "command",
            "command": "f=\"$CLAUDE_PROJECT_DIR/.claude/scripts/session-handoff.py\"; [ -f \"$f\" ] && python3 \"$f\" || true"
          }
        ]
      }
    ]
  }
}
```

## Dev stand and rollout

Claude does not run the stand or the production host itself. `/run-script` writes
`run/run_<os>.sh` for the current step; you run it as is and tell Claude the log is
ready.

- First run: the skill copies its skeleton – `.claude/stand.md` (machines, `.env`,
  production state, test cases) and `run/` (`run_linux.sh`, `stand/`, `checks/`). Fill
  in `.claude/stand.md` together with Claude. The template update never touches
  these files.
- `run/checks/` – one behaviour per file. A branch that adds behaviour adds a check;
  `/close` reminds you when it does not. Checks accumulate: every rehearsal runs all
  of them.
- Before a release whose runbook changes production, run `/rehearsal`: the stand goes
  to the production state, the runbook is executed with its own files, the answers
  are compared with the base, all checks run, the rollback is proven.

## Typical workday

```text
0. Session start – Claude reads:
   docs/product.md → .context/blueprint.md → open tasks → .context/status.md

1. Pick a task
   → /next            (or /task <title> for a new one)

2. Discuss
   → /architect
   Claude asks questions, checks the product boundary, writes ## Plan into the card.
   Decisions worth an ADR are listed as candidates – record them with /record.
   → /check-plan      (optional) a fresh agent rechecks the plan, you agree on fixes

2a. Shortcut – everything is discussed
   → /go
   Plan, /check-plan, code, /polish, verification with /code-review, commits,
   /close – without stops. Stops only for your steps (push, release), a conflict
   with an ADR or non-goal, or a check it cannot fix. Its own decisions are listed
   under "Decided without you".

3. Implement
   → /dev             Claude implements the plan on feature/<slug>, with tests

4. Commit
   → /commit          Claude shows what goes in, waits for confirmation
   → /polish          (optional, before the final commit)

5. Task done
   → /close           card deleted (Closes-Task commit), branch merged or PR opened

6. Every few tasks
   → /report, /sync   or the shortcut /summary

7. Periodically
   → /retro
```

## Updating the workflow

The template is the reference. `.claude/scripts/workflow.sh update` brings the
workflow files to the current template: it runs `install.sh` of the template, which
reads the install manifest `.claude/workflow-template/manifest`.

- `WORKFLOW.md` and the files of `.claude/skills/`, `.claude/rules/`,
  `.claude/scripts/`, `.claude/runner/` are replaced. Files the template removed are
  deleted.
- If you changed a template file, the update asks: keep yours or take the new one.
  The default is keep. The summary names these files.
- `CLAUDE.md`, `.context/`, `docs/` and your own files in `.claude/` stay. For
  `CLAUDE.md` the update prints the diff of the template version.
- `.claude/workflow.conf` keeps your values. For a new key the update asks, the
  default is the template value.
- Your additions to the workflow live in `.claude/rules/project-workflow.md`: the
  template does not ship this file.
- The update needs a clean working tree. It commits once on the new branch
  `feature/workflow-update-<YYYY-MM-DD>` from the integration branch (`main`, `dev`
  in the `dev` model, `origin/<branch>` with `MERGE_MODE=pr`); a task branch stays
  as it is. Devmeta profiles commit to the current branch. `--yes` takes the
  default answers without questions.

## Commits

Format: `type: description`, trailer `Task: <slug>` on implementation commits.

| Type        | When                                        |
| ----------- | ------------------------------------------- |
| `feat:`     | new functional code                         |
| `fix:`      | bug fix                                     |
| `docs:`     | documentation only                          |
| `refactor:` | refactoring without behavior change         |
| `test:`     | tests                                       |
| `chore:`    | infrastructure, configuration, dependencies |

## Project documentation

Paths for the `project` profile. Devmeta profiles move or drop some of them – see
Profiles below and `.claude/workflow.conf`.

| File                         | Purpose                                                                           |
| ---------------------------- | --------------------------------------------------------------------------------- |
| `CLAUDE.md`                  | Instructions for Claude                                                           |
| `docs/product.md`            | What the product is: purpose, users, non-goals, boundary – yours to decide        |
| `docs/decisions/`            | ADRs, one file each; `README.md` is a generated index                             |
| `.context/blueprint.md`      | How the system is built                                                           |
| `.context/tasks/`            | Task cards; the plan of a task lives in its card                                  |
| `.context/status.md`         | Implementation snapshot, generated, not committed                                 |
| `.context/discussions/`      | Discussions between people                                                        |
| `.context/history/retros/`   | Retrospectives                                                                    |
| `.context/notes/`            | Your private notes – not committed                                                |
| `.claude/workflow.conf`      | Profile, branch model, merge mode, hosting, paths                                 |
| `.claude/rules/`             | Workflow, text and project rules; your workflow additions – `project-workflow.md` |
| `.claude/workflow-template/` | Install manifest for the update – do not edit                                     |

## Profiles

`PROFILE` in `.claude/workflow.conf` (`.claude/rules/profiles.md`):

- `project` – code and context in one repository.
- `own-oss` – this is a private devmeta repository; your public code is in `code/`
  and receives no workflow files. Public ADRs – `code/docs/decisions/`.
- `contribution` – private devmeta for a contribution to someone else's project;
  your fork is in `code/`, every task ends in a pull request upstream, no ADRs.

New machine for a devmeta repository: clone it, run
`.claude/scripts/workflow.sh bootstrap`.
