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
  Choosing `pr` is the owner's standing permission to push task branches – only task
  branches. After a rebase of an already pushed task branch, push it with
  `--force-with-lease`; never force-push anything else.
- With `pr`, merge on the hosting with a merge commit or a rebase merge. A squash
  merge must keep the `Closes-Task:` trailer as the last line of the message,
  otherwise `workflow.sh done` misses the task.

### No direct commits in `pr`

With `MERGE_MODE=pr` never commit to `main` or `dev` of the code repository. Every
change reaches them through a pull request, also a change without a task card: new
cards, documentation, a one-line fix.

- A change without a card waits uncommitted for the nearest pull request of the day
  and goes into it as a commit of its own: one change, one commit. The nearest pull
  request is a task branch before `/close` or the push of the kept checks in
  `/lead`. With a rebase merge one commit is undone by one `git revert`, so a change
  needs no pull request of its own.
- When no pull request comes that day, or the owner asks for one now, the changes
  get their own branch `feature/<slug>`, the slug names the change:
  `feature/factory-cards`. `/commit` creates it when the current branch is `main`
  or `dev`; `/close` opens the pull request and has no card to delete.
- Exception: the first commit of a new repository, while `origin` has no integration
  branch yet.
- The context repository of devmeta profiles is not affected: it has only `main`.

## Never without an explicit request of the owner

- push `main`, `dev` or tags;
- merge `dev` → `main`;
- force-push anything except a task branch in `MERGE_MODE=pr`, `git reset --hard`,
  history rewriting outside the task branch.
