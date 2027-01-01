---
name: run-script
description: "In a project with a dev stand or another machine Claude cannot reach: write run/run_<os>.sh for a step that runs there – a dev stand with Docker, a production host, the owner's Windows workstation: preflight, checks with expected values, logs, cleanup. The owner runs the file as is, Claude reads the log. Use when the owner types /run-script or a step needs commands Claude cannot run here."
argument-hint: "[step]"
---

# Run script on another machine

Triggered by: `/run-script`, and by any step that needs commands executed on a machine
Claude Code cannot run them on itself (a stand with Docker, a production host, the
owner's Windows workstation). `/rehearsal` builds on this skill.

The skill is portable: nothing below names a project. Project facts (stand layout,
networks, test clients, which secrets must stay empty) live in the project file
`.claude/stand.md`. The template does not ship it and `update` never touches it.

---

## First run in a project

If `run/` does not exist, set it up from `.claude/skills/run-script/skeleton/` before
step 1. The copies belong to the project: the template update does not change them.

- `skeleton/stand.md` → `.claude/stand.md`; fill it in with the owner. A rehearsal on a
  guessed stand state is a feature test.
- `skeleton/run/` → `run/`: `run_linux.sh`, `stand/base.sh`, `stand/prod.sh`,
  `stand/checks.sh`, `checks/README.md`, `checks/10_example.sh`. Fill in the `TODO`
  places; replace `10_example.sh` with the first real check.
- `skeleton/tests/test_run_scripts.py` → the test directory of the project, if the
  project runs pytest; fix the depth in `parents[…]`.
- `.gitattributes`: `run/*.sh text eol=lf` and `run/**/*.sh text eol=lf`.
- `.gitignore`: `run/*.log` and `run/logs/` (the template block already has them).
- Check: `bash -n` on every `run/**/*.sh`.

The first `/run-script` is a simple step: bring the stand up and pass preflight.

---

## Why scripts and not chat commands

Commands pasted from chat drift: the owner copies half a block, runs it from the wrong
directory, on the wrong branch, or with a stale `.env`. A script in git is versioned
with the code it checks, reviewed with the MR, and runs the same way every time. The
owner runs the file as is.

---

## Files

| File                                   | Machine                                | Shell                           |
| -------------------------------------- | -------------------------------------- | ------------------------------- |
| `run/run_linux.sh`                     | Linux host (stand, server)             | bash                            |
| `run/run_win.sh`                       | Windows workstation                    | Git Bash (bash, not PowerShell) |
| `run/run_<os>.log`                     | last run, written by the script itself | –                               |
| `run/logs/run_<os>-<UTC>-<commit>.log` | every run                              | –                               |

- One file per OS. A repository keeps only the files for machines it actually uses. When
  a step has no work for one OS, that script prints "nothing to run for this step" and
  exits 0 – it does not stay with the previous step's commands.
- `run/*.log` and `run/logs/` are in `.gitignore`.
- `run/*.sh` is checked out with LF on every OS: `.gitattributes` has `run/*.sh text
  eol=lf`. A CRLF script fails in Git Bash with `$'\r': command not found`.
- Helper files the step needs (SQL, Python) live next to the code they check
  (`run/sql/`, `deploy/…`), not inline in the script, when they exceed a few lines or
  are reused by a runbook.

---

## Algorithm

### 1. Decide what the step must prove

Write it down before writing bash: one sentence per check, with the expected value.
"Service healthy within 3 min", "4 rows finished", "answers equal to base: 0 diffs". A
step without an expected value is not a check – it is a log dump.

### 2. Rewrite the script

The scenario `run/run_<os>.sh` is rewritten for each step. Do not append to the previous
step: stale steps run again and hide what the current one tests.

Two things are **not** rewritten and not copied into the scenario:

- stand helpers – `run/stand/*.sh`, connected with `source`. A missing helper is added
  there, not in the scenario;
- behaviour checks – `run/checks/*.sh`. They accumulate, and a rollout rehearsal runs
  all of them (`/rehearsal`).

Older scenarios stay in git history (`git log -- run/run_linux.sh`).

Header comment, in this order:

1. What the file is and that the owner runs it as is.
2. How to start: `git fetch && git switch <branch> && git pull`, then `bash
   run/run_<os>.sh` from any directory. `git pull` is not inside the script.
3. Current step: date, what it proves, why (ADR, task).
4. Numbered steps with their expected results.
5. What the script changes on the machine and what it leaves (data, schema, containers)
   – and what it restores on exit.
6. Where the output goes and what to do after: "bring the output to the chat or say the
   log is ready".

Body skeleton:

```bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p run/logs
RUN_LOG="run/logs/run_linux-$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD).log"
exec > >(tee run/run_linux.log "$RUN_LOG") 2>&1

step() { echo; echo "=== $* ($(date '+%H:%M:%S'))"; }
stop() { echo "$*" >&2; echo "Run not finished. Output – ${RUN_LOG}." >&2; exit 1; }
ok()   { echo "  ok: $*"; }
```

### 3. Preflight – fail before touching anything

The first step only reads. It stops with a message that says what to do:

- branch is the expected one, the tree is clean, `HEAD` equals `origin/<branch>` (`git
  fetch -q` first) – otherwise the owner runs an old version of the script;
- tools exist: Docker reachable, `uv`, `psql` image, Python;
- configuration: `.env` exists and equals the reference copy if the project has one;
  keys the step relies on have the expected values;
- **outward-facing secrets are empty** when the step must not reach the outside: chat
  IDs, callback URLs, mail – a test run must not post to a real channel;
- inputs are readable: files, corpora, mounted paths, permissions of the run user;
- time windows, if the step depends on the time of day.

### 4. Write the steps

- `step "N. what"` before each step; the step name says what is checked.
- Every check ends with `ok "…"` or `stop "…"` with the received and expected value.
- **No silent waits.** A command that runs longer than ~30 s without output gets a line
  before it ("18 cases, ~90 s, output suppressed") or progress inside the loop. The
  owner reads silence as a hang.
- Waits are bounded: loop with a timeout, then `stop` with the last state.
- Every long-running external command has its exit code captured (`rc=0; cmd || rc=$?`)
  when a non-zero code is an expected outcome to report, not a reason to abort.
- No secrets, tokens or personal data in the output. Personal data files (documents,
  corpora) are copied only into git-ignored directories of this machine; the script
  checks `git check-ignore` before copying.
- A loop over a file whose body runs `docker compose exec`, `docker run -i`, `ssh` or
  anything else that reads stdin reads the file through its own descriptor: `while read
  -r -u 3 …; do …; done 3<"$FILE"`. Otherwise the first iteration's command swallows the
  rest of the file and the loop silently runs once.
- Print identifiers needed for the follow-up (request ids, task ids, run labels), so the
  analysis does not depend on re-running.

### 5. Cleanup and failure diagnostics

```bash
shutdown() {
    local rc=$?
    if [[ -n "$STARTED" && "$rc" != 0 ]]; then
        # logs before the containers disappear
        docker compose … logs --no-color --tail 120 <services> || true
    fi
    [[ -n "$STARTED" ]] && <stop what the script started>
    exit "$rc"
}
trap shutdown EXIT
```

- What the script started, it stops – also on failure. What it found running and did not
  start (shared infrastructure), it leaves alone.
- On failure, dump the logs of the services under test **before** stopping them: without
  them the next run is a blind retry.

### 6. Windows specifics (`run/run_win.sh`, Git Bash)

- Bash from Git for Windows, started as `bash run/run_win.sh`. Not PowerShell, not WSL.
- Paths: use relative paths from the repo root; for Windows-native tools convert with
  `cygpath -w`. Do not hard-code `C:\…`.
- `python` (not `python3`); `py -3` if only the launcher exists. Check in preflight.
- Interactive TTY tools (`docker exec -it`, `psql` prompts) need `winpty`; prefer
  non-interactive forms (`-T`, `-c`, `-f`).
- Console encoding: set `PYTHONIOENCODING=utf-8` and `PYTHONUTF8=1` before Python;
  Cyrillic output otherwise breaks the log.
- Proxy and certificates: corporate proxy variables are inherited; a step that must
  bypass them sets `NO_PROXY` explicitly. Certificates – path from `.env`.
- Claude Code cannot read files on the Windows machine. The owner brings the result one
  of two ways: pastes the output (or its tail from the first `stop`) into the chat, or
  copies `run/run_win.log` into the project directory Claude Code can read. The script
  prints both options at the end. The log must therefore not contain secrets or personal
  data.

### 7. Hand over

- `bash -n run/run_<os>.sh` before committing.
- Do not commit yourself: offer «Commit by `/commit`?»
  (`.claude/rules/skill-boundaries.md`, «An offer to commit»). After the commit, in
  `MERGE_MODE=pr`, push the task branch: the owner pulls it from `origin`. Inside
  `/go` the script goes into the commits of the task.
- Tell the owner the exact command, roughly how long the run takes, and where the run
  stops for a decision, if anywhere.

### 8. Read the result

- Linux machine with a shared filesystem: read `run/logs/run_linux-<UTC>-<commit>.log`
  yourself – do not ask the owner to paste it. Check that the commit in the file name is
  the one you pushed: an older commit means the owner ran a stale script.
- Windows: the pasted output or the copied log.
- Report: which steps passed, the first failure with its received/expected value, your
  reading of the cause. A failure on a known limitation (ADR) is reported as such, not
  as a new defect. If the cause is not visible in the output, the next script adds the
  diagnostics – do not guess.

---

## Constraints

- Do not put `git pull`, `git push`, `git commit` or merges into the script.
- Do not make the script interactive: no prompts, no `read`.
- Do not leave the previous step's commands in the scenario. This does not apply to
  `run/stand/` and `run/checks/`.
- Do not let a test run reach real outward channels (chats, callbacks, mail).
- Do not paste the script's commands into the chat as an alternative way to run it.
