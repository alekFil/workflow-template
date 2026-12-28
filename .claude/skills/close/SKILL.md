---
name: close
description: "Close the current task: delete its card with a Closes-Task commit, then merge the branch locally, or push it, open a pull request and finish after the merge, as the branch rules say. Only on the owner's explicit /close."
disable-model-invocation: true
argument-hint: "[<branch>] [--force]"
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

- `<branch>` – close the named context branch instead of the current branch:
  `/close feature/context-2026-12-28` from a task branch. The current branch and the
  work tree do not change. Only a context branch can be named: a task branch is
  closed from itself, because step 3 commits on the current branch. Without it
  `/close` closes the current branch.
- `--force` – accepted and changes nothing: `/close` has no confirmation step. The
  stops below still apply (uncommitted changes, a rebase conflict, a rejected push).

The **context branch** `feature/context-<date>` holds the changes without a task card
in `MERGE_MODE=pr` (`.claude/rules/branching.md`, «No direct commits in `pr`»). It
has no card; its pull request collects the changes of one or several days.

## Algorithm

### 1. Check the branch

The branch is `<branch>` from the arguments, otherwise the current branch of the code
repository:

```bash
git -C <CODE_DIR> branch --show-current
```

A named branch must exist locally and be a context branch; otherwise report it and
stop.

- `feature/context-<date>`, optionally with a suffix `-<n>` – the context branch;
  target: the integration branch. No card.
- `feature/<slug>` – target: the integration branch
  (`.claude/rules/branching.md`).
- `hotfix/<slug>` – dev model only; target: `main`.
- A branch recorded in a card's `branch:` field – target: the integration branch.
- Any other branch – report: "Cannot close – not on a task branch." Stop.

The card is the current task card (`.claude/rules/artifacts.md`).

For the context branch first run `merge-state` (below). On `MERGED` go to step 7
(pass 2). Otherwise make sure the branch is still open:

```bash
.claude/scripts/workflow.sh context-branch
```

- The output is this branch – it is open, go on.
- Another name – the branch is finished: its pushed version is merged, or it is
  deleted on `origin`. Do not push it. Report its commits after the push
  (`git -C <CODE_DIR> log --oneline origin/<target>..<branch>`) and that the next
  `/commit` of a change without a task moves them into the new context branch. Stop.
- An error – report its message and stop.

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

A named branch that is not the current one has no work tree: skip this check. The
uncommitted files of the current branch stay as they are.

If the project has `run/checks/` and the branch changes runtime behaviour (source
code, migrations, image versions) without touching `run/checks/`, tell the owner which
behaviour has no check. It is a reminder, not a stop.

### 3. Delete the task card

With `CODE_DIR=.` the card is on the task branch. Delete it there. A `hotfix/*`
branch comes from `main` and has no card: its card is deleted on `dev` after the
merge (end of step 6).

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

If the card was never created or is already deleted, or the branch is the context
branch – skip this step silently. Before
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

A named branch that is not the current one is rebased in a temporary work tree, so
the current branch and its files stay:

```bash
git -C <CODE_DIR> worktree add -q <temporary directory> <branch>
git -C <temporary directory> rebase <remote ref of the target>
git -C <CODE_DIR> worktree remove <temporary directory>
```

On conflict run `git -C <temporary directory> rebase --abort`, remove the temporary
work tree and report the conflict: the owner switches to the branch and repeats
`/close` there. If `worktree add` refuses (the branch is checked out in another work
tree), report it and stop.

### 5. Integrate

**`MERGE_MODE=local`:**

```bash
git -C <CODE_DIR> checkout <target>
git -C <CODE_DIR> merge --ff-only <branch>
git -C <CODE_DIR> branch -d <branch>
```

Then delete the attempt branches of the task: the runner keeps the work of a failed
run in `attempt/<slug>-<n>` (`template/WORKFLOW.md`, «Attempt»). An attempt is never
merged, so `-D`. Only names `attempt/<slug>-<number>` match: `attempt/<slug>-bar-1`
belongs to another task and stays.

```bash
git -C <CODE_DIR> for-each-ref --format='%(refname)' refs/heads/attempt/ |
  sed 's|^refs/heads/||' | grep -E '^attempt/<slug>-[0-9]+$' |
  while read -r name; do git -C <CODE_DIR> branch -D "$name"; done
```

**`MERGE_MODE=pr`:** push only the task branch or the context branch, never `main`
or `dev`, and open a pull request. People merge it on the hosting.

`.claude/scripts/workflow.sh hosting` prints the hosting: `HOSTING` from
`.claude/workflow.conf`, or the address of `origin` when the key is empty. The title is
the card `title`; without a card – the subject of the oldest commit of the branch.
The context branch has the title `Context <date>: <N> changes without a task`, the
date from its name. Its description lists the subjects of its commits:
`git -C <CODE_DIR> log --reverse --format='- %s' origin/<target>..<branch>`. A
repeated pass 1 updates the open pull request: give it the new description if `gh`
is at hand.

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
  Context branch: <name>, <N> commits without a pull request – /close <name>
```

The context branch line – only in `MERGE_MODE=pr`, when a task branch is closed, the
open context branch (`workflow.sh context-branch`) exists locally and has commits
after its pushed version. `<N>` is
`git -C <CODE_DIR> rev-list --count <name> --not origin/<target> origin/<name>`;
without `origin/<name>` (never pushed) leave it out. The context branch
itself reports `Context branch closed: <name>` instead of `Task closed`, without the
card line.

In `MERGE_MODE=pr` the link to the pull request (or to its creation) is mandatory.
In the same response start the watcher – Bash with `run_in_background`:

```bash
.claude/scripts/workflow.sh watch-merge <branch> <target>
```

It asks the remote every 15 seconds with plain git and exits with `MERGED` or
`CLOSED`. Tell the owner that `/close` finishes by itself after the merge while this
session is open.

- `MERGED` – run step 7 right away, without waiting for the owner.
- `CLOSED` – report that the branch was deleted without a merge, and wait. For the
  context branch run the check of step 1 first: a merged context branch with commits
  after the push is `CLOSED` here, and the report says what step 1 says.

Contribution profile: do not start the watcher, an upstream review can take weeks. The
owner repeats `/close` after the merge.

Dev model, `hotfix/*` merged into `main` locally: rebase `dev` onto `main`, then
delete the card on `dev` (with `CODE_DIR=.`), because the card was committed there:

```bash
git checkout dev && git rebase main
git rm <TASKS_DIR>/<slug>.md
git commit -m "chore: close task <slug>" -m "Closes-Task: <slug>"
```

Rebasing `dev` is allowed here only in `MERGE_MODE=local` and only when `dev` is not
pushed ahead of the remote; otherwise report the two commands to the owner.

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

- Push only in `MERGE_MODE=pr`, only the task branch or the context branch
- Never merge the pull request and never enable auto-merge: the owner does it
- Never merge `dev` → `main`: that is a release decision of the owner
- Never push the context repository: the owner does it
