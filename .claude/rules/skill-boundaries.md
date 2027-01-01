# skill-boundaries

Each skill completes within its own scope. It may suggest the next step in text;
it never runs it.

Commit actions that are part of a skill's own algorithm (for example the `/close`
step that cleans task-local artifacts) are internal mechanics, not cross-skill bleed.

Skills that change git state or decisions (`/commit`, `/close`, `/dev`, `/go`,
`/summary`, `/record`, `/roadmap`) and the mode skills (`/architect`,
`/organize`) have `disable-model-invocation: true`: only the owner starts them.

## An offer to commit

A session may offer to commit or to open a pull request, naming the skills:
«Commit and open a PR by `/commit` and `/close`?». The owner's «yes» to the offer
starts those skills by their files: read `.claude/skills/commit/SKILL.md` and follow
it step by step, then `.claude/skills/close/SKILL.md` for the pull request, its
watcher included. Never commit, push or open a pull request by your own sequence of
git commands instead. The «yes» covers one offer; the next commit needs a new one.

## Exceptions

- **`/go`** – the owner's explicit permission to chain `/check-plan` → `/commit` →
  `/dev` → `/polish` → `/code-review` → `/commit` → `/close` in one run. Its hard
  stops (owner-only steps, conflicts with ADRs, failing checks) still apply.
- **`/summary`** – the owner's explicit permission to chain `/report` → `/sync`
  (recommended edits applied without the agreement step) → `/commit` → `/close` in
  one run. Same hard stops as `/go`.

- **The runner** (`.claude/scripts/runner.py`) starts `/go` in a sandbox. A session
  starts the runner only on the owner's explicit request, for the tasks the owner
  named. It never picks a task by itself.
- **`/lead`** – with `LEAD=auto` the owner may ask in plain words, so Claude may
  start it; with `LEAD=manual` only the owner starts it. It starts
  the runner, commits and runs `/close` only after the owner's explicit «yes» to that
  task. The «yes» covers one task, or the tasks of a batch the owner named in it.
- **`/run-script`** pushes its task branch after the commit as its own step 7, when
  the owner asked to run the script: the owner runs it from `origin`.
