#!/bin/bash
# Checks workflow.sh context-branch and context-commit: the name of the context branch,
# open and finished branches after every kind of merge, the three cases of the current
# branch, the carry of unpushed commits (UC9), and that a refusal changes nothing.
# Usage: bash scripts/tests/workflow-context.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-context-test-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export WORKFLOW_DATE=2026-12-28

fail() {
    echo "FAIL: $CASE: $*" >&2
    exit 1
}

# setup <name> [merge mode]: a bare origin and a clone with a copy of workflow.sh and a
# workflow.conf (both ignored). The clone goes to REPO; main holds card.md and a.txt.
setup() {
    git init -q --bare -b main "$TMP/$1.git"
    REPO="$TMP/$1"
    git clone -q "$TMP/$1.git" "$REPO" 2>/dev/null
    git -C "$REPO" symbolic-ref HEAD refs/heads/main
    mkdir -p "$REPO/.claude/scripts"
    cp "$ROOT/.claude/scripts/workflow.sh" "$REPO/.claude/scripts/workflow.sh"
    printf 'MERGE_MODE=%s\n' "${2:-pr}" > "$REPO/.claude/workflow.conf"
    echo ".claude/" > "$REPO/.gitignore"
    printf '1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n' > "$REPO/card.md"
    echo a > "$REPO/a.txt"
    git -C "$REPO" add .gitignore card.md a.txt
    git -C "$REPO" commit -q -m "init"
    git -C "$REPO" push -q -u origin main 2>/dev/null
}

wf() {
    OUT=$(cd "$REPO" && bash .claude/scripts/workflow.sh "$@" 2>&1) && CODE=0 || CODE=$?
}

g() { git -C "$REPO" "$@"; }

expect_ok() { [ "$CODE" = 0 ] || fail "exit $CODE: $OUT"; }

expect_refused() {
    [ "$CODE" != 0 ] || fail "not refused: $OUT"
    if [ -n "${1:-}" ]; then
        grep -qF -- "$1" <<< "$OUT" || fail "no \"$1\" in: $OUT"
    fi
}

expect_eq() { [ "$1" = "$2" ] || fail "$3: expected \"$2\", got \"$1\""; }

# The state a refusal must not change: refs, HEAD, index, work tree.
snapshot() {
    {
        g for-each-ref --format='%(refname) %(objectname)' refs/heads
        g symbolic-ref HEAD
        g ls-files -s --debug | grep -v -E '^ *(ctime|mtime|dev|uid|size|flags):'
        g status --porcelain=v1 -uall
        (cd "$REPO" && find . -path ./.git -prune -o -type f -print0 | sort -z \
            | xargs -0 sha1sum)
    } | sha1sum
}

# push_branch <branch>: as /close does, with upstream.
push_branch() { g push -q -u origin "$1" 2>/dev/null; }

# On a clone of origin: merge a branch into main the way the hosting does.
hosting() {
    local how="$1" branch="$2" work="$TMP/hosting-$RANDOM"
    git clone -q "$(g remote get-url origin)" "$work" 2>/dev/null
    case "$how" in
        ff) git -C "$work" push -q origin "origin/$branch:refs/heads/main" 2>/dev/null ;;
        merge)
            git -C "$work" merge -q --no-ff -m "Merge $branch" "origin/$branch"
            git -C "$work" push -q origin main 2>/dev/null
            ;;
        rebase)
            git -C "$work" checkout -q -b tmp "origin/$branch"
            git -C "$work" rebase -q --force-rebase origin/main
            git -C "$work" push -q origin tmp:main 2>/dev/null
            ;;
        squash)
            git -C "$work" merge -q --squash "origin/$branch" >/dev/null
            git -C "$work" commit -q -m "Squash $branch"
            git -C "$work" push -q origin main 2>/dev/null
            ;;
    esac
    rm -rf "$work"
}

# main_commit <file> <content>: someone else's commit on main of origin.
main_commit() {
    local work="$TMP/main-$RANDOM"
    git clone -q "$(g remote get-url origin)" "$work" 2>/dev/null
    printf '%b' "$2" > "$work/$1"
    git -C "$work" add "$1"
    git -C "$work" commit -q -m "other: $1"
    git -C "$work" push -q origin main 2>/dev/null
    rm -rf "$work"
}

delete_on_origin() { g push -q origin ":refs/heads/$1" 2>/dev/null; }

# 1. MERGE_MODE=local: both commands refuse and name the mode.
CASE="local"
setup local local
wf context-branch
expect_refused "MERGE_MODE=local"
echo x > "$REPO/n.md"
before=$(snapshot)
wf context-commit -m "docs: n" n.md
expect_refused "MERGE_MODE=local"
expect_eq "$(snapshot)" "$before" "state"

# 2. The name: WORKFLOW_DATE, suffix for a name taken here and on origin; a bad date.
CASE="name"
setup name
wf context-branch
expect_ok
expect_eq "$OUT" "feature/context-2026-12-28" "name"
g push -q origin main:refs/heads/feature/context-2026-12-28 2>/dev/null
wf context-branch
expect_eq "$OUT" "feature/context-2026-12-28-2" "name taken on origin"
g branch feature/context-2026-12-28-2
g config branch.feature/context-2026-12-28-2.merge refs/heads/feature/context-2026-12-28-2
wf context-branch
expect_eq "$OUT" "feature/context-2026-12-28-3" "name taken here by a finished branch"
OUT=$(cd "$REPO" && WORKFLOW_DATE=28.12.2026 bash .claude/scripts/workflow.sh context-branch 2>&1) \
    && CODE=0 || CODE=$?
expect_refused "WORKFLOW_DATE"

# 3. UC1, UC2: from main the commit goes to a new branch, the owner moves there with
# the other uncommitted files; main does not move; a second commit adds to the branch.
CASE="uc1"
setup uc1
main_tip=$(g rev-parse main)
echo "roadmap" >> "$REPO/card.md"
echo "other" > "$REPO/other.txt"
echo "a2" > "$REPO/a.txt"
wf context-commit -m "docs: roadmap" -m "Why: grooming." card.md
expect_ok
expect_eq "$(g branch --show-current)" "feature/context-2026-12-28" "current branch"
expect_eq "$(g rev-parse main)" "$main_tip" "main"
expect_eq "$(g log -1 --format=%B | sed '/^$/d')" "docs: roadmap
Why: grooming." "message"
expect_eq "$(g show --name-only --format= HEAD)" "card.md" "files of the commit"
expect_eq "$(g status --porcelain=v1 -uall)" " M a.txt
?? other.txt" "other files"
[ -z "$(g config branch.feature/context-2026-12-28.merge || true)" ] || fail "upstream set"
echo "task" > "$REPO/new.md"
wf context-commit -m "docs: card new" new.md
expect_ok
expect_eq "$(g rev-list --count main..feature/context-2026-12-28)" "2" "commits"
expect_eq "$(g status --porcelain=v1 -uall)" " M a.txt
?? other.txt" "other files after UC2"
# UC2: the branch is pushed, its pull request is open; a commit still goes there.
push_branch feature/context-2026-12-28
g checkout -q main
wf context-branch
expect_eq "$OUT" "feature/context-2026-12-28" "open after push"

# 4. UC3: from a task branch the commit goes to the context branch without a checkout;
# the path returns to HEAD; HEAD, the other files and the index stay.
CASE="uc3"
setup uc3
g checkout -q -b feature/runner-isolation
echo "code" > "$REPO/code.py"
g add code.py
echo "a-task" > "$REPO/a.txt"
echo "card" > "$REPO/usage-alerts.md"
head=$(g rev-parse HEAD)
wf context-commit -m "docs: card usage-alerts" usage-alerts.md
expect_ok
expect_eq "$(g branch --show-current)" "feature/runner-isolation" "current branch"
expect_eq "$(g rev-parse HEAD)" "$head" "HEAD"
[ ! -e "$REPO/usage-alerts.md" ] || fail "usage-alerts.md stays in the work tree"
expect_eq "$(g status --porcelain=v1 -uall)" " M a.txt
A  code.py" "other files"
expect_eq "$(g show feature/context-2026-12-28:usage-alerts.md)" "card" "card on the branch"
expect_eq "$(g rev-parse feature/context-2026-12-28^)" "$(g rev-parse origin/main)" "base"
# A changed and a deleted tracked file, the change staged: back to HEAD after the commit.
echo "edit" >> "$REPO/card.md"
g add card.md
g rm -q -f a.txt
wf context-commit -m "docs: card and a" card.md a.txt
expect_ok
expect_eq "$(g status --porcelain=v1 -uall)" "A  code.py" "status after the second commit"
expect_eq "$(cat "$REPO/a.txt")" "a" "a.txt back"
expect_eq "$(g show --name-status --format= feature/context-2026-12-28 | sort)" "D	a.txt
M	card.md" "second commit"

# 5. The change goes as a patch: an earlier commit of the context branch in the same
# file stays; a change that does not apply is refused and nothing changes.
CASE="patch"
setup patch
g checkout -q -b feature/t
sed -i 's/^1$/one/' "$REPO/card.md"
wf context-commit -m "docs: line 1" card.md
expect_ok
sed -i 's/^9$/nine/' "$REPO/card.md"
wf context-commit -m "docs: line 9" card.md
expect_ok
expect_eq "$(g show feature/context-2026-12-28:card.md | sed -n '1p;9p' | tr '\n' ' ')" \
    "one nine " "both lines"
sed -i 's/^1$/uno/' "$REPO/card.md"
before=$(snapshot)
wf context-commit -m "docs: line 1 again" card.md
expect_refused "does not apply"
expect_eq "$(snapshot)" "$before" "state after the refusal"
# No change at all, an unknown path: refused.
g checkout -q card.md
wf context-commit -m "docs: nothing" card.md
expect_refused "no change"
wf context-commit -m "docs: missing" missing.md
expect_refused
wf context-commit card.md
expect_refused "Usage"

# 6. The switch from main is blocked by another uncommitted file: nothing changes.
CASE="blocked"
setup blocked
g checkout -q -b feature/t
echo "context" > "$REPO/a.txt"
wf context-commit -m "docs: a" a.txt
expect_ok
g checkout -q main
echo "local" > "$REPO/a.txt"
echo "staged" > "$REPO/s.md"
g add s.md
echo "card-edit" >> "$REPO/card.md"
before=$(snapshot)
wf context-commit -m "docs: card" card.md
expect_refused "block"
expect_eq "$(snapshot)" "$before" "state after the refusal"

# 7. Two open context branches, origin down: refused.
CASE="refusals"
setup refusals
g branch feature/context-2026-12-27
g branch feature/context-2026-12-28
wf context-branch
expect_refused "More than one"
g branch -D -q feature/context-2026-12-28
g remote set-url origin "$TMP/nowhere.git"
wf context-branch
expect_refused "origin does not answer"

# 8. Finished after a fast-forward, a merge commit, a rebase, a squash, a deletion on
# origin without a merge: the next commit goes to a new branch with a suffix.
for how in ff merge rebase squash deleted; do
    CASE="finished-$how"
    setup "finished-$how"
    g checkout -q -b feature/t
    echo "c1" > "$REPO/c1.md"
    wf context-commit -m "docs: c1" c1.md
    expect_ok
    push_branch feature/context-2026-12-28
    if [ "$how" = deleted ]; then
        delete_on_origin feature/context-2026-12-28
    else
        hosting "$how" feature/context-2026-12-28
    fi
    wf context-branch
    expect_eq "$OUT" "feature/context-2026-12-28-2" "next branch"
    echo "c2" > "$REPO/c2.md"
    wf context-commit -m "docs: c2" c2.md
    expect_ok
    expect_eq "$(g rev-list --count origin/main..feature/context-2026-12-28-2)" "1" "commits"
done

# 9. UC9: the pull request is merged, the branch has commits after the push; the current
# branch is the finished one: the new branch holds its unpushed commits, the owner moves.
CASE="uc9"
setup uc9
echo "c1" > "$REPO/c1.md"
wf context-commit -m "docs: c1" c1.md
expect_ok
push_branch feature/context-2026-12-28
echo "late" > "$REPO/late.md"
wf context-commit -m "docs: late" late.md
expect_ok
hosting merge feature/context-2026-12-28
echo "c3" > "$REPO/c3.md"
wf context-commit -m "docs: c3" c3.md
expect_ok
expect_eq "$(g branch --show-current)" "feature/context-2026-12-28-2" "current branch"
expect_eq "$(g log --format=%s origin/main..HEAD | tr '\n' ' ')" "docs: c3 docs: late " "commits"

# 10. UC9 after a squash merge, the branch deleted on origin and pruned, and a later
# commit of main in the same file: only the unpushed commit moves.
CASE="uc9-squash"
setup uc9-squash
g checkout -q -b feature/t
sed -i 's/^2$/two/' "$REPO/card.md"
wf context-commit -m "docs: line 2" card.md
expect_ok
push_branch feature/context-2026-12-28
g checkout -q feature/context-2026-12-28
sed -i 's/^8$/eight/' "$REPO/card.md"
wf context-commit -m "docs: line 8" card.md
expect_ok
g checkout -q feature/t
hosting squash feature/context-2026-12-28
delete_on_origin feature/context-2026-12-28
g fetch -q --prune origin
main_commit card.md '1\nTWO\n3\n4\n5\n6\n7\n8\n9\n10\n'
echo "c3" > "$REPO/c3.md"
wf context-commit -m "docs: c3" c3.md
expect_ok
expect_eq "$(g log --format=%s origin/main..feature/context-2026-12-28-2 | tr '\n' ' ')" \
    "docs: c3 docs: line 8 " "commits"
expect_eq "$(g show feature/context-2026-12-28-2:card.md | sed -n '2p;8p' | tr '\n' ' ')" \
    "TWO eight " "card"

# 10a. The finished branch stays after its commits moved: a later new branch does not
# move them again when the integration branch has them, also after an edit of the same
# lines; an empty commit after the push is skipped.
CASE="carry-once"
setup carry-once
g checkout -q -b feature/t
echo "c1" > "$REPO/c1.md"
wf context-commit -m "docs: c1" c1.md
expect_ok
push_branch feature/context-2026-12-28
g checkout -q feature/context-2026-12-28
sed -i 's/^5$/five/' "$REPO/card.md"
wf context-commit -m "docs: line 5" card.md
expect_ok
g commit -q --allow-empty -m "empty"
g checkout -q feature/t
hosting merge feature/context-2026-12-28
echo "c2" > "$REPO/c2.md"
wf context-commit -m "docs: c2" c2.md
expect_ok
expect_eq "$(g log --format=%s origin/main..feature/context-2026-12-28-2 | tr '\n' ' ')" \
    "docs: c2 docs: line 5 " "commits of the second branch"
g checkout -q feature/context-2026-12-28-2
sed -i 's/^five$/FIVE/' "$REPO/card.md"
wf context-commit -m "docs: line 5 again" card.md
expect_ok
g checkout -q feature/t
push_branch feature/context-2026-12-28-2
hosting merge feature/context-2026-12-28-2
echo "c3" > "$REPO/c3.md"
wf context-commit -m "docs: c3" c3.md
expect_ok
expect_eq "$(g log --format=%s origin/main..feature/context-2026-12-28-3 | tr '\n' ' ')" \
    "docs: c3 " "commits of the third branch"

# 11. A pre-commit hook that refuses: nothing changes.
CASE="hook"
setup hook
g checkout -q -b feature/t
printf '#!/bin/sh\necho "hook says no" >&2\nexit 1\n' > "$REPO/.git/hooks/pre-commit"
chmod +x "$REPO/.git/hooks/pre-commit"
echo "c" > "$REPO/c.md"
before=$(snapshot)
wf context-commit -m "docs: c" c.md
expect_refused "pre-commit"
expect_eq "$(snapshot)" "$before" "state after the refusal"

echo "OK: workflow.sh context-branch and context-commit"
