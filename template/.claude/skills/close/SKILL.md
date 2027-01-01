---
name: close
description: "Close the current task: delete its card with a Closes-Task commit, then merge the branch locally, or push it, open a pull request and finish after the merge, as the branch rules say. Only on the owner's explicit /close."
disable-model-invocation: true
argument-hint: "[--force]"
---

# Close task

Settings – `.claude/workflow.conf`. Branch model and merge mode –
`.claude/rules/branching.md`. Task cards – `.claude/rules/artifacts.md`.
Missing keys mean `BRANCH_MODEL=trunk`, `MERGE_MODE=local`.

The **code repository** is `CODE_DIR`; run its git commands as `git -C <CODE_DIR>`.
The **context repository** is the root. With `CODE_DIR=.` they are the same.

In `MERGE_MODE=pr` the command has two passes:

- **Pass 1** – steps 2–6: delete the card, push the branch, open the pull request,
  start the watcher.
- **Pass 2** – step 7: after the merge, update the target and delete the local
  branch. The watcher starts it; if the session ended earlier, the owner repeats
  `/close` on the task branch.

"Pull request" also means a GitLab merge request.

## Arguments

`/close` has no confirmation step. `--force` is accepted and changes nothing: the
stops below still apply (uncommitted changes, a rebase conflict, a rejected push).

## Algorithm

### 1. Check the branch

In the code repository:

```bash
git -C <CODE_DIR> branch --show-current
```

- `feature/<slug>` – target: the integration branch
  (`.claude/rules/branching.md`).
- `hotfix/<slug>` – dev model only; target: `main`.
- A branch recorded in a card's `branch:` field – target: the integration branch.
- Any other branch – report: "Cannot close – not on a task branch." Stop.

The card is the current task card (`.claude/rules/artifacts.md`).

In `MERGE_MODE=pr` choose the pass:

```bash
.claude/scripts/workflow.sh merge-state <branch> <target>
```

- `NEW` or `OPEN` – pass 1, go on to step 2.
- `MERGED` – pass 2, go to step 7.
- `CLOSED` – the remote branch is gone and its commits are not in the target. Report
  it with `git -C <CODE_DIR> cherry -v <remote>/<target> <branch>` and stop.
- An error – the remote does not answer. Report and stop.

### 2. Nothing left to commit

Run `git status` in both repositories. If there are uncommitted changes – suggest
`/commit` first. Stop.

Exception in `MERGE_MODE=pr`: changes without a task (other cards, documents) go into
this pull request (`.claude/rules/branching.md`, «No direct commits in `pr`»). List
them and offer to commit each change as a commit of its own. After the owner's «yes»
commit them by `.claude/skills/commit/SKILL.md` and go on. After «no» – stop: the
rebase of step 4 needs a clean working copy. Inside `/go` do not ask: commit them the
same way and name them in the report.

If the project has `run/checks/` and the branch changes runtime behaviour (source
code, migrations, image versions) without touching `run/checks/`, tell the owner which
behaviour has no check. It is a reminder, not a stop.

### 3. Delete the task card

With `CODE_DIR=.` the card is on the task branch. Delete it there. A `hotfix/*`
branch comes from `main` and has no card: its card is deleted on `dev` after the
merge (end of step 6). In `MERGE_MODE=pr` the deletion goes into the next pull
request to `dev` as a change without a task.

```bash
git rm <TASKS_DIR>/<slug>.md
git commit -m "chore: close task <slug>" -m "Closes-Task: <slug>"
```

In devmeta profiles the card is in the context repository on `main`. Delete it there,
and list the code branch and its commits in the message body:

```bash
git rm <TASKS_DIR>/<slug>.md
git commit -m "chore: close task <slug>" \
  -m "Code: <branch>, <short hashes of the task commits in CODE_DIR>" \
  -m "Closes-Task: <slug>"
```

If the card has `milestone`, every commit with `Closes-Task:` in this skill adds
the trailer `Milestone: <value>` after it in the same paragraph, so
`workflow.sh done` shows the stage.

If the card was never created or is already deleted – skip this step silently. Before
deleting, move any
open `## ADR candidates` into the report (step 6): the owner decides on them.

### 4. Update the branch

Rebase onto the target. In `MERGE_MODE=pr` rebase onto the remote state:
`origin/<target>`, in the contribution profile `upstream/<UPSTREAM_BRANCH>`.

```bash
git -C <CODE_DIR> fetch --all --prune
git -C <CODE_DIR> rebase <target or its remote ref>
```

On conflict – stop and report:

```text
Conflict during rebase. Resolve manually, then:
  git -C <CODE_DIR> rebase --continue
After that repeat /close.
```

### 5. Integrate

**`MERGE_MODE=local`:**

```bash
git -C <CODE_DIR> checkout <target>
git -C <CODE_DIR> merge --ff-only <branch>
git -C <CODE_DIR> branch -d <branch>
```

Then delete the attempt branches of the task: the runner keeps the work of a failed
run in `attempt/<slug>-<n>`. An attempt is never merged, so `-D`. Only names
`attempt/<slug>-<number>` match: `attempt/<slug>-bar-1` belongs to another task and
stays.

```bash
git -C <CODE_DIR> for-each-ref --format='%(refname)' refs/heads/attempt/ |
  sed 's|^refs/heads/||' | grep -E '^attempt/<slug>-[0-9]+$' |
  while read -r name; do git -C <CODE_DIR> branch -D "$name"; done
```

**`MERGE_MODE=pr`:** push only the task branch, never `main` or `dev`, and open a
pull request. People merge it on the hosting.

`.claude/scripts/workflow.sh hosting` prints the hosting: `HOSTING` from
`.claude/workflow.conf`, or the address of `origin` when the key is empty. The title is
the card `title`; without a card – the subject of the oldest commit of the branch.

`gitlab` – the push itself opens the merge request, no CLI is needed. Option values
have no line breaks:

```bash
git -C <CODE_DIR> push -u --force-with-lease origin <branch> \
  -o merge_request.create \
  -o merge_request.target=<target> \
  -o merge_request.remove_source_branch \
  -o merge_request.title="<title>"
```

`github` or `other` – push, then open the pull request:

```bash
git -C <CODE_DIR> push -u --force-with-lease origin <branch>
gh pr create --base <target> --head <branch> --title "<title>" --body "<summary>"
```

- `gh` is optional and only for `github`. If it is missing or not logged in, or the
  hosting is `other`, give the owner the creation link from the push output. For
  GitHub the link is
  `https://github.com/<owner>/<repo>/compare/<target>...<branch>?expand=1`.
- `--force-with-lease` matters on a repeated pass 1 after review changes: the branch
  was rebased and must replace its pushed version. The open pull request is updated;
  do not create a second one, report its link.
- If the lease rejects the push, `origin` has commits that are not here. Stop and
  report.
- Contribution profile: the pull request goes to the upstream repository:
  `gh pr create --repo <UPSTREAM_REPO> --base <UPSTREAM_BRANCH>
  --head <fork owner>:<branch>`.
  Title and body follow the upstream `CONTRIBUTING`; no workflow references.
  Without `gh`, and for a fork on GitLab, push without options and give the link.
- Keep the local branch: pass 2 deletes it.

### 6. Report

```text
Task closed: <slug>
  Code: <branch> → <target> (merged locally | pull request <url>)
  Card: deleted, Closes-Task commit <hash>
  Attempts: <deleted attempt branches, "none", or "after the merge" in MERGE_MODE=pr>
  ADR candidates: <list or "none"> – record with /record if needed
```

In `MERGE_MODE=pr` the link to the pull request (or to its creation) is mandatory.
In the same response start the watcher – Bash with `run_in_background`:

```bash
.claude/scripts/workflow.sh watch-merge <branch> <target>
```

It asks the remote every 15 seconds with plain git and exits with `MERGED` or
`CLOSED`. Tell the owner that `/close` finishes by itself after the merge while this
session is open.

- `MERGED` – run step 7 right away, without waiting for the owner.
- `CLOSED` – report that the branch was deleted without a merge, and wait.

Contribution profile: do not start the watcher, an upstream review can take weeks. The
owner repeats `/close` after the merge.

Dev model, `hotfix/*` merged into `main` locally: merge `main` into `dev`, then
delete the card on `dev` (with `CODE_DIR=.`), because the card was committed there:

```bash
git checkout dev && git merge main
git rm <TASKS_DIR>/<slug>.md
git commit -m "chore: close task <slug>" -m "Closes-Task: <slug>"
```

Never rebase `dev`: it rewrites history outside the task branch
(`.claude/rules/branching.md`).

### 7. Pass 2 – finish after the merge

```bash
.claude/scripts/workflow.sh finish-merge <branch> <target>
```

The command checks the merge again, updates the local target by fast-forward and
deletes the local task branch and the attempt branches `attempt/<slug>-<n>` of the
task. The slug comes from the `Closes-Task:` line of the branch, otherwise from the
branch name. If another branch is checked out, it stays checked out. An attempt that
git keeps (checked out in a worktree) is named in the output as kept.

A batch branch of `/lead` carries several `Closes-Task:` lines. The command then also
deletes the branch `feature/<slug>` of each task, here and on `origin`, when the batch
branch holds its work. A task branch with other work stays and is named in the output
as kept.
If the command refuses (uncommitted changes, commits in the local target that are not
on the remote) – report its output and stop. Never reset the target.

```text
Merged: <branch> → <target>, local branch deleted.
  Attempts: <deleted attempt branches or "none">
  Task branches: <deleted and kept task branches of a batch, or "none">
```

## Constraints

- Push only in `MERGE_MODE=pr`, only the task branch
- Never merge the pull request and never enable auto-merge: the owner does it
- Never merge `dev` → `main`: that is a release decision of the owner
- Never push the context repository: the owner does it
