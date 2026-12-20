#!/bin/bash
# Checks that workflow.sh finish-merge deletes the attempt branches attempt/<slug>-<n>
# of the merged task and the task branches of a merged batch, keeps every other branch,
# and deletes nothing when it refuses.
# Usage: bash scripts/tests/workflow-finish-merge.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-finish-merge-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

# setup <name>: a bare origin and a clone with a copy of workflow.sh in .claude/scripts/
# (workflow.sh runs git two levels above itself). The clone goes to REPO.
setup() {
    git init -q --bare -b main "$TMP/$1.git"
    REPO="$TMP/$1"
    git clone -q "$TMP/$1.git" "$REPO" 2>/dev/null
    git -C "$REPO" symbolic-ref HEAD refs/heads/main
    mkdir -p "$REPO/.claude/scripts"
    cp "$ROOT/.claude/scripts/workflow.sh" "$REPO/.claude/scripts/workflow.sh"
    echo ".claude/" > "$REPO/.gitignore"
    git -C "$REPO" add .gitignore
    git -C "$REPO" commit -q -m "init" -m "Closes-Task: older"
    git -C "$REPO" push -q -u origin main
}

# commit <message...>: a commit that changes a file, each argument a paragraph.
commit() {
    local args=() m
    for m in "$@"; do args+=(-m "$m"); done
    date +%s%N >> "$REPO/file.txt"
    git -C "$REPO" add file.txt
    git -C "$REPO" commit -q "${args[@]}"
}

# attempts <name...>: local branches from the current commit.
attempts() {
    local b
    for b in "$@"; do git -C "$REPO" branch "$b"; done
}

# task <branch> <trailer slug or "">: a task branch from main with two commits,
# pushed with upstream; the last commit is the commit of /close.
task() {
    git -C "$REPO" checkout -q -b "$1" main
    commit "feat: work"
    if [ -n "$2" ]; then
        commit "chore: close task $2" "Closes-Task: $2
Milestone: mvp" "Co-Authored-By: Someone <someone@example.com>"
    else
        commit "docs: no card"
    fi
    commit "test: after the close"
    git -C "$REPO" push -q -u origin "$1" 2>/dev/null
}

# merge_ff <branch>: the hosting merges the branch with a fast-forward.
merge_ff() {
    git -C "$REPO" push -q origin "$1:main" 2>/dev/null
}

# merge_rebase <branch>: the hosting rebases the branch onto main, new hashes.
merge_rebase() {
    local work="$TMP/rebase-$RANDOM"
    git clone -q "$(git -C "$REPO" remote get-url origin)" "$work" 2>/dev/null
    git -C "$work" checkout -q -b tmp "origin/$1"
    git -C "$work" rebase -q --force-rebase origin/main
    git -C "$work" push -q origin tmp:main 2>/dev/null
    rm -rf "$work"
}

finish() {
    OUT=$(bash "$REPO/.claude/scripts/workflow.sh" finish-merge "$1" main 2>&1) && CODE=0 || CODE=$?
}

has() { git -C "$REPO" show-ref --verify --quiet "refs/heads/$1"; }

expect_branches() {
    local b
    for b in "$@"; do has "$b" || fail "$CASE: branch $b is gone"; done
}

expect_gone() {
    local b
    for b in "$@"; do ! has "$b" || fail "$CASE: branch $b stays"; done
}

expect_out() {
    [ "$OUT" = "$1" ] || fail "$CASE: output
--- expected
$1
--- actual
$OUT"
}

# 1. A branch name of another project, the slug from the trailer; fast-forward merge.
CASE="trailer"
setup trailer
git -C "$REPO" checkout -q main
attempts attempt/foo-1 attempt/foo-12 attempt/foo-bar-1 attempt/foo-x attempt/older-1 \
    attempt/123-crash-1 attempt/foo-2-1
task fix/123-crash foo
git -C "$REPO" checkout -q main
merge_ff fix/123-crash
git -C "$REPO" checkout -q fix/123-crash
finish fix/123-crash
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch fix/123-crash deleted.
Attempt branches deleted: attempt/foo-1, attempt/foo-12."
expect_gone fix/123-crash attempt/foo-1 attempt/foo-12
expect_branches attempt/foo-bar-1 attempt/foo-x attempt/older-1 attempt/123-crash-1 \
    attempt/foo-2-1

# 2. No trailer: the slug from the branch name; rebase merge; another branch is checked
# out; no attempts of other names are touched.
CASE="name"
setup name
attempts attempt/baz-1 attempt/baz-2 attempt/bazz-1
task feature/baz ""
merge_rebase feature/baz
git -C "$REPO" checkout -q attempt/bazz-1
finish feature/baz
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/baz deleted.
Attempt branches deleted: attempt/baz-1, attempt/baz-2."
expect_gone feature/baz attempt/baz-1 attempt/baz-2
expect_branches attempt/bazz-1

# 3. The local target already holds the branch (pulled before finish-merge): the slug
# from the trailer of the branch by the earlier value of main in the reflog.
CASE="pulled"
setup pulled
attempts attempt/qux-1 attempt/older-1
task fix/7-qux qux
merge_ff fix/7-qux
git -C "$REPO" checkout -q main
git -C "$REPO" pull -q --ff-only
finish fix/7-qux
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch fix/7-qux deleted.
Attempt branches deleted: attempt/qux-1."
expect_branches attempt/older-1

# 3a. A branch without a card, pulled before: the trailer of an older task in main is
# not taken, the slug comes from the branch name.
CASE="pulled-cardless"
setup cardless
attempts attempt/older-1 attempt/cards-1
task feature/cards ""
merge_ff feature/cards
git -C "$REPO" checkout -q main
git -C "$REPO" pull -q --ff-only
finish feature/cards
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/cards deleted.
Attempt branches deleted: attempt/cards-1."
expect_branches attempt/older-1

# 3b. Pulled before and no reflog of the target: no trailer is guessed from the history
# of main; the slug from the name matches nothing, every attempt stays.
CASE="no-reflog"
setup noreflog
attempts attempt/older-1 attempt/nr-1
task fix/9-crash nr
merge_ff fix/9-crash
git -C "$REPO" checkout -q main
git -C "$REPO" pull -q --ff-only
git -C "$REPO" reflog expire --expire=all --all
finish fix/9-crash
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch fix/9-crash deleted."
expect_branches attempt/older-1 attempt/nr-1

# 4. An attempt checked out in a worktree stays, the rest goes, exit 0.
CASE="worktree"
setup worktree
attempts attempt/wt-1 attempt/wt-2
git -C "$REPO" worktree add -q "$TMP/worktree-wt" attempt/wt-1
task feature/wt wt
merge_ff feature/wt
finish feature/wt
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/wt deleted.
Attempt branches deleted: attempt/wt-2.
Attempt branches kept: attempt/wt-1."
expect_branches attempt/wt-1

# 5. No attempts: the output is one line, as before.
CASE="none"
setup none
attempts attempt/other-1
task feature/plain plain
merge_ff feature/plain
finish feature/plain
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/plain deleted."
expect_branches attempt/other-1

# 6. Not merged: the refusal deletes nothing.
CASE="open"
setup open
attempts attempt/op-1
task feature/op op
finish feature/op
[ "$CODE" = 1 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "feature/op is OPEN, not MERGED – nothing is changed."
expect_branches feature/op attempt/op-1

# 7. Merged, but uncommitted changes on the branch: the refusal deletes nothing.
CASE="dirty"
setup dirty
attempts attempt/dt-1
task feature/dt dt
merge_ff feature/dt
echo change >> "$REPO/file.txt"
finish feature/dt
[ "$CODE" = 1 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "feature/dt is merged, but it has uncommitted changes – nothing is changed."
expect_branches feature/dt attempt/dt-1

# 8. Merged, but the local main has a commit that is not on origin: the fast-forward
# fails, the refusal deletes nothing.
CASE="ahead"
setup ahead
attempts attempt/ah-1
task feature/ah ah
merge_ff feature/ah
git -C "$REPO" checkout -q main
commit "local only"
finish feature/ah
[ "$CODE" != 0 ] || fail "$CASE: exit 0: $OUT"
expect_branches feature/ah attempt/ah-1

# 9. The remote does not answer: the refusal deletes nothing.
CASE="offline"
setup offline
attempts attempt/off-1
task feature/off off
merge_ff feature/off
git -C "$REPO" remote set-url origin "$TMP/missing.git"
finish feature/off
[ "$CODE" = 1 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "The remote does not answer – try again later."
expect_branches feature/off attempt/off-1

# chain <branch> <from> <slug>: a task branch of a batch from another branch, with the
# commit of /close, pushed with upstream as the runner pushes it with --no-pr.
chain() {
    git -C "$REPO" checkout -q -b "$1" "$2"
    commit "feat: work of $3"
    commit "chore: close task $3" "Closes-Task: $3"
    git -C "$REPO" push -q -u origin "$1" 2>/dev/null
}

# batch <name>: the batch branch from the current commit, pushed with upstream.
batch() {
    git -C "$REPO" checkout -q -b "$1"
    git -C "$REPO" push -q -u origin "$1" 2>/dev/null
}

on_origin() { [ -n "$(git -C "$REPO" ls-remote origin "refs/heads/$1")" ]; }

# 9a. A batch of two tasks, the second from the first: the batch branch is merged,
# finish-merge deletes the task branches here and on origin; done shows both tasks.
CASE="batch"
setup batch
attempts attempt/one-1 attempt/two-1
chain feature/one main one
chain feature/two feature/one two
batch feature/night
git -C "$REPO" checkout -q main
merge_ff feature/night
finish feature/night
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/night deleted.
Attempt branches deleted: attempt/one-1, attempt/two-1.
Task branches deleted: feature/two, origin/feature/two, feature/one, origin/feature/one."
expect_gone feature/night feature/one feature/two
! on_origin feature/one || fail "$CASE: origin/feature/one stays"
! on_origin feature/two || fail "$CASE: origin/feature/two stays"
DONE=$(bash "$REPO/.claude/scripts/workflow.sh" done)
grep -q " one $" <<< "$DONE" || fail "$CASE: done misses one: $DONE"
grep -q " two $" <<< "$DONE" || fail "$CASE: done misses two: $DONE"

# 9b. /close rebased the batch branch onto a moved main, the hosting merged it with a
# rebase: the task branches hold the same work under other hashes and go too.
CASE="batch-rebased"
setup rebased
chain feature/ra main ra
chain feature/rb feature/ra rb
batch feature/night
git -C "$REPO" checkout -q main
echo other > "$REPO/other.txt"
git -C "$REPO" add other.txt
git -C "$REPO" commit -q -m "other work on main"
git -C "$REPO" push -q origin main 2>/dev/null
git -C "$REPO" checkout -q feature/night
git -C "$REPO" rebase -q main
git -C "$REPO" push -q --force-with-lease origin feature/night 2>/dev/null
merge_rebase feature/night
git -C "$REPO" checkout -q main
finish feature/night
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/night deleted.
Task branches deleted: feature/rb, origin/feature/rb, feature/ra, origin/feature/ra."
expect_gone feature/ra feature/rb

# 9c. A task branch that got a commit after the batch branch was made, and a task
# branch on origin that moved past the batch: both stay and are named.
CASE="batch-kept"
setup kept
chain feature/ka main ka
chain feature/kb feature/ka kb
batch feature/night
git -C "$REPO" checkout -q feature/ka
commit "late work"
git -C "$REPO" checkout -q main
work="$TMP/kept-late"
git clone -q "$(git -C "$REPO" remote get-url origin)" "$work" 2>/dev/null
git -C "$work" checkout -q feature/kb
echo late >> "$work/late.txt"
git -C "$work" add late.txt
git -C "$work" commit -q -m "late on origin"
git -C "$work" push -q origin feature/kb 2>/dev/null
merge_ff feature/night
finish feature/night
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/night deleted.
Task branches deleted: feature/kb, origin/feature/ka.
Task branches kept: origin/feature/kb, feature/ka."
expect_branches feature/ka
on_origin feature/kb || fail "$CASE: origin/feature/kb is gone"

# 9d. One task: a branch feature/<slug> of another task stays, here and on origin.
CASE="single"
setup single
task feature/sa sa
git -C "$REPO" checkout -q main
task feature/sb sb
git -C "$REPO" checkout -q main
merge_ff feature/sa
finish feature/sa
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "main updated to $(git -C "$REPO" rev-parse --short main), local branch feature/sa deleted."
expect_branches feature/sb
on_origin feature/sb || fail "$CASE: origin/feature/sb is gone"
on_origin feature/sa || fail "$CASE: origin/feature/sa is gone: the hosting deletes it, not finish-merge"

# 9e. A batch that is not merged: the refusal deletes no task branch.
CASE="batch-open"
setup batchopen
chain feature/oa main oa
batch feature/night
finish feature/night
[ "$CODE" = 1 ] || fail "$CASE: exit $CODE: $OUT"
expect_branches feature/night feature/oa
on_origin feature/oa || fail "$CASE: origin/feature/oa is gone"

# 9f. Squash merge of a batch: a task branch only on origin goes there; a branch in the
# batch without a close commit and the branch of a task closed in main before the batch
# stay, here and on origin.
CASE="batch-squash"
setup squash
chain feature/old main old
merge_ff feature/old
git -C "$REPO" checkout -q main
git -C "$REPO" merge -q --ff-only feature/old
chain feature/qa main qa
chain feature/qb feature/qa qb
git -C "$REPO" checkout -q -b feature/fresh feature/qa
git -C "$REPO" push -q -u origin feature/fresh 2>/dev/null
git -C "$REPO" checkout -q feature/qb
batch feature/night
git -C "$REPO" checkout -q main
git -C "$REPO" branch -q -D feature/qa
work="$TMP/squash-merge"
git clone -q "$(git -C "$REPO" remote get-url origin)" "$work" 2>/dev/null
git -C "$work" merge -q --squash origin/feature/night >/dev/null 2>&1
git -C "$work" commit -q -m "feat: the batch" -m "Closes-Task: qa
Closes-Task: qb"
git -C "$work" push -q origin HEAD:main 2>/dev/null
finish feature/night
[ "$CODE" = 0 ] || fail "$CASE: exit $CODE: $OUT"
expect_gone feature/night feature/qb
! on_origin feature/qa || fail "$CASE: origin/feature/qa stays"
! on_origin feature/qb || fail "$CASE: origin/feature/qb stays"
expect_branches feature/fresh feature/old
on_origin feature/fresh || fail "$CASE: origin/feature/fresh is gone"
on_origin feature/old || fail "$CASE: origin/feature/old is gone"
DONE=$(bash "$REPO/.claude/scripts/workflow.sh" done)
grep -q " qa,qb $" <<< "$DONE" || fail "$CASE: done misses qa, qb: $DONE"

# 9g. A batch closed without a merge: the refusal deletes no task branch.
CASE="batch-closed"
setup batchclosed
chain feature/ca main ca
chain feature/cb feature/ca cb
batch feature/night
git -C "$REPO" checkout -q main
git -C "$REPO" push -q origin --delete feature/night 2>/dev/null
finish feature/night
[ "$CODE" = 1 ] || fail "$CASE: exit $CODE: $OUT"
expect_out "feature/night is CLOSED, not MERGED – nothing is changed."
expect_branches feature/night feature/ca feature/cb
on_origin feature/ca || fail "$CASE: origin/feature/ca is gone"
on_origin feature/cb || fail "$CASE: origin/feature/cb is gone"

# 10. Both layers keep the same finish-merge and the same /close.
CASE="layers"
for f in .claude/scripts/workflow.sh .claude/skills/close/SKILL.md; do
    cmp -s "$ROOT/$f" "$ROOT/template/$f" || fail "$CASE: $f differs from template/$f"
done

echo "workflow-finish-merge: OK"
