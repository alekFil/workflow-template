# branching

Branch model and merge mode are settings in `.claude/workflow.conf`:
`BRANCH_MODEL` and `MERGE_MODE`. All git commands run in the code repository
(`CODE_DIR`). Missing keys mean `BRANCH_MODEL=trunk`, `MERGE_MODE=local`.

## Branch model

| `BRANCH_MODEL` | Branches                                         | Task branch goes to                      | Release                                  |
| -------------- | ------------------------------------------------ | ---------------------------------------- | ---------------------------------------- |
| `trunk`        | `main`, `feature/<slug>`                         | `main`                                   | every merge into `main`                  |
| `dev`          | `main`, `dev`, `feature/<slug>`, `hotfix/<slug>` | `feature/*` → `dev`, `hotfix/*` → `main` | the owner merges `dev` → `main` manually |

## Integration branch

Task branches start from the integration branch and go back into it:

| Case                   | Integration branch                                    |
| ---------------------- | ----------------------------------------------------- |
| `BRANCH_MODEL=trunk`   | `main`                                                |
| `BRANCH_MODEL=dev`     | `dev` (`hotfix/*`: `main`)                            |
| `PROFILE=contribution` | `upstream/<UPSTREAM_BRANCH>` – fetch before branching |

In `MERGE_MODE=pr` use the remote state: branch from and rebase onto
`origin/<branch>` (contribution: `upstream/<UPSTREAM_BRANCH>`) after `git fetch`.

## Task branch name

`feature/<slug>` after the task card (`hotfix/<slug>` in the dev model). When the
project prescribes other names (contribution: upstream `CONTRIBUTING`), use them and
record the name in the card's frontmatter: `branch: fix/123-crash`.

## Merge mode

- `local` – `/close` rebases the task branch onto its target and merges it with
  `--ff-only` on this machine. History stays linear. Nothing is pushed.
- `pr` – `/close` pushes the task branch to `origin` and opens a pull request;
  people review and merge it on the hosting. A background watcher then updates the
  local target and deletes the task branch. GitHub and GitLab are told apart by the
  address of `origin` or by `HOSTING`; `gh` and `glab` are not required.
  Choosing `pr` is the owner's standing permission to push task branches and the
  context branch – only these. After a rebase of an already pushed task branch or
  context branch, push it with `--force-with-lease`; never force-push anything else.
- With `pr`, merge on the hosting with a merge commit or a rebase merge. A squash
  merge must keep the `Closes-Task:` trailer as the last line of the message,
  otherwise `workflow.sh done` misses the task.

### No direct commits in `pr`

With `MERGE_MODE=pr` never commit to `main` or `dev` of the code repository. Every
change reaches them through a pull request, also a change without a task card: new
cards, documentation, a one-line fix.

- A change without a task card goes to the **context branch**
  `feature/context-<YYYY-MM-DD>`, the date of its creation: cards for later,
  `/roadmap`, discussions, summaries, ADRs, a fix without a card. There is one open
  context branch; changes of several days go into it, until its pull request is
  merged.
- `/commit` puts such a change there by `.claude/scripts/workflow.sh context-commit`:
  from the integration branch the owner moves to the context branch, from a task
  branch the task branch stays checked out. `.claude/scripts/workflow.sh
  context-branch` prints its name.
- Only `/close` pushes the context branch and opens its pull request, when the owner
  calls it: `/close` on the branch, or `/close feature/context-<date>` from another
  branch. A repeated `/close` updates the same pull request.
- The context branch is finished when its pushed version is in the integration branch,
  or when it is deleted on `origin` after the push. The next change starts a new
  context branch; unpushed commits of the finished one move into it.
- Not in the context branch: the card of a task taken now (the first commit of its
  task branch), an edit of a card that has an open task branch (that branch), the
  workflow update branch `feature/workflow-update-<date>`.
- Exception: the first commit of a new repository, while `origin` has no integration
  branch yet.
- `MERGE_MODE=local`: a change without a task goes straight to the integration branch.
- The context repository of devmeta profiles is not affected: it has only `main`. A
  code change without a card in `code/` gets its own branch `feature/<slug>`.

## Never without an explicit request of the owner

- push `main`, `dev` or tags;
- merge `dev` → `main`;
- force-push anything except a task branch or the context branch in
  `MERGE_MODE=pr`, `git reset --hard`, history rewriting outside the task branch and
  the context branch.
