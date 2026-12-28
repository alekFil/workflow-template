#!/bin/bash
# The kept acceptance of the task context-branch: workflow.sh context-branch and
# context-commit put every change without a task into one context branch
# feature/context-<date>; the skills and the rule of both layers describe it.
# One line per check: OK or FAIL, [new] or [keep], the text.
# Usage: bash scripts/tests/workflow-context-accept.sh
set -uo pipefail
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT" || exit 1

TMP=$(mktemp -d "${TMPDIR:-/tmp}/accept-context-XXXXXX")
cleanup() {
    case "$TMP" in
        */accept-context-??????) rm -rf -- "$TMP" ;;
    esac
}
trap cleanup EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
export WORKFLOW_DATE=2026-01-15
CTX=feature/context-2026-01-15
T=.context/tasks
FAILS=0

# check <new|keep> <text> <function>: one line per check.
check() {
    local marker="$1" text="$2"
    shift 2
    if "$@" >/dev/null 2>&1; then
        echo "OK [$marker] $text"
    else
        echo "FAIL [$marker] $text"
        FAILS=$((FAILS + 1))
    fi
}

# setup <name> [merge mode]: a bare origin and a clone (REPO) with workflow.sh and
# four task cards a, b, e, h of nine lines each, pushed to origin/main. Edits of one
# file in two branches stay two lines apart: a 3-way merge rejects adjacent edits.
setup() {
    git init -q --bare -b main "$TMP/$1.git"
    REPO="$TMP/$1"
    git clone -q "$TMP/$1.git" "$REPO" 2>/dev/null
    git -C "$REPO" symbolic-ref HEAD refs/heads/main
    mkdir -p "$REPO/.claude/scripts" "$REPO/$T"
    cp "$ROOT/.claude/scripts/workflow.sh" "$REPO/.claude/scripts/workflow.sh"
    printf 'BRANCH_MODEL=trunk\nMERGE_MODE=%s\nCODE_DIR=.\n' "${2:-pr}" > "$REPO/.claude/workflow.conf"
    echo ".claude/" > "$REPO/.gitignore"
    local c
    for c in a b e h; do
        printf 'title %s\nline 2\nline 3\nline 4\nline 5\nline 6\nline 7\nline 8\nline 9\n' "$c" > "$REPO/$T/$c.md"
    done
    echo code > "$REPO/code.txt"
    git -C "$REPO" add -A
    git -C "$REPO" commit -q -m "init"
    git -C "$REPO" push -q -u origin main 2>/dev/null
}

# host <name>: a second clone of the origin of REPO, plays the hosting (HOST).
host() {
    HOST="$TMP/$1-host"
    git clone -q "$(git -C "$REPO" remote get-url origin)" "$HOST" 2>/dev/null
}

wf() {
    (cd "$REPO" && bash .claude/scripts/workflow.sh "$@")
}

g() {
    git -C "$REPO" "$@"
}

# set_line <card> <line number> <text>
set_line() {
    sed -i "$2s/.*/$3/" "$REPO/$T/$1.md"
}

card() {
    printf 'title %s\nnew card\n' "$1" > "$REPO/$T/$1.md"
}

current() {
    g branch --show-current
}

subject() {
    g log -1 --format=%s "$1"
}

# names <rev> – the files the commit changes, sorted, on one line.
names() {
    g diff --name-only "$1^" "$1" | sort | tr '\n' ' '
}

sum() {
    sha256sum < "$1"
}

# ---------------------------------------------------------------- main path: UC1, UC5
setup r1
OUT=$(wf context-branch 2>&1)
t_names_new() {
    [ "$OUT" = "$CTX" ] && [ -z "$(g for-each-ref refs/heads/feature/)" ]
}
check new "context-branch names $CTX on a clean clone and creates no branch" t_names_new

echo dirty >> "$REPO/code.txt"
echo notes > "$REPO/notes.txt"
card c
set_line a 2 "a line 2 by context"
wf context-commit -m "docs: card c" -m "Why: test paragraph" $T/c.md $T/a.md >/dev/null 2>&1
t_main_moves() {
    [ "$(current)" = "$CTX" ] &&
        [ "$(g rev-parse HEAD^)" = "$(g rev-parse origin/main)" ] &&
        [ "$(subject HEAD)" = "docs: card c" ] &&
        g log -1 --format=%B HEAD | grep -qx "Why: test paragraph" &&
        [ "$(names HEAD)" = "$T/a.md $T/c.md " ] &&
        [ -z "$(g status --porcelain -- $T)" ] &&
        [ "$(g rev-parse main)" = "$(g rev-parse origin/main)" ]
}
check new "context-commit on main creates the context branch from origin/main, moves there and commits only the named paths with every paragraph" t_main_moves

t_dirty_moves() {
    [ "$(current)" = "$CTX" ] &&
        ! g diff --quiet -- code.txt &&
        [ -f "$REPO/notes.txt" ] &&
        [ -n "$(g status --porcelain -- notes.txt)" ]
}
check new "other uncommitted files move with the owner to the context branch and stay uncommitted" t_dirty_moves

t_not_pushed() {
    [ "$(current)" = "$CTX" ] &&
        [ -z "$(g ls-remote origin "refs/heads/feature/*")" ] &&
        [ -z "$(g config "branch.$CTX.merge")" ]
}
check new "context-commit pushes nothing and the context branch has no upstream" t_not_pushed

TIP=$(g rev-parse --verify -q "$CTX" || echo none)
set_line b 3 "b line 3 by context"
wf context-commit -m "docs: card b" $T/b.md >/dev/null 2>&1
t_on_ctx() {
    [ "$TIP" != none ] &&
        [ "$(current)" = "$CTX" ] &&
        [ "$(g rev-parse HEAD^)" = "$TIP" ] &&
        [ "$(subject HEAD)" = "docs: card b" ] &&
        [ "$(names HEAD)" = "$T/b.md " ] &&
        ! g diff --quiet -- code.txt &&
        [ -f "$REPO/notes.txt" ]
}
check new "context-commit on the open context branch is a plain commit of the named path only" t_on_ctx

g switch -q main 2>/dev/null
TIP=$(g rev-parse --verify -q "$CTX" || echo none)
set_line a 8 "a line 8 by main"
wf context-commit -m "docs: card a from main" $T/a.md >/dev/null 2>&1
t_main_edit() {
    [ "$TIP" != none ] &&
        [ "$(current)" = "$CTX" ] &&
        [ "$(g rev-parse HEAD^)" = "$TIP" ] &&
        [ "$(names HEAD)" = "$T/a.md " ] &&
        g show "HEAD:$T/a.md" | grep -qx "a line 2 by context" &&
        g show "HEAD:$T/a.md" | grep -qx "a line 8 by main" &&
        ! g diff --quiet -- code.txt &&
        [ "$(g rev-parse main)" = "$(g rev-parse origin/main)" ]
}
check new "from main, an edit of a file the context branch changed lands as an edit, and the owner moves there" t_main_edit

g switch -q main 2>/dev/null
TIP=$(g rev-parse --verify -q "$CTX" || echo none)
set_line a 2 "a line 2 by main, conflicting"
wf context-commit -m "docs: conflict from main" $T/a.md >/dev/null 2>&1
RC=$?
t_main_conflict() {
    [ "$TIP" != none ] && [ "$RC" -ne 0 ] &&
        [ "$(current)" = "main" ] &&
        [ "$(g rev-parse "$CTX")" = "$TIP" ] &&
        grep -qx "a line 2 by main, conflicting" "$REPO/$T/a.md" &&
        ! g diff --quiet -- code.txt
}
check new "from main, an edit that does not apply on the context branch is refused and nothing changes" t_main_conflict
g checkout -q -- $T/a.md 2>/dev/null

TIP=$(g rev-parse --verify -q "$CTX" || echo none)
set_line b 3 "b line 3 by main, not named"
card m
wf context-commit -m "docs: card m" $T/m.md >/dev/null 2>&1
RC=$?
t_main_blocked() {
    [ "$TIP" != none ] && [ "$RC" -ne 0 ] &&
        [ "$(current)" = "main" ] &&
        [ "$(g rev-parse "$CTX")" = "$TIP" ] &&
        [ -f "$REPO/$T/m.md" ] &&
        grep -qx "b line 3 by main, not named" "$REPO/$T/b.md"
}
check new "from main, an unnamed uncommitted file that blocks the move to the context branch: refused, nothing changes" t_main_blocked
g checkout -q -- $T/b.md code.txt 2>/dev/null
rm -f -- "$REPO/$T/m.md" "$REPO/notes.txt"

t_old_branch_kept() {
    local out
    out=$(WORKFLOW_DATE=2026-01-16 wf context-branch 2>&1) && [ "$out" = "$CTX" ]
}
check new "context-branch on the next day names the open branch of the day before" t_old_branch_kept

# ---------------------------------------------------------------- task branch: UC3, UC8
g switch -q -c feature/task-x origin/main 2>/dev/null
echo work >> "$REPO/code.txt"
g commit -q -am "feat: work"
echo staged >> "$REPO/code.txt"
g add code.txt
set_line b 5 "b line 5 by task, not named"
echo scratch > "$REPO/scratch.txt"
card d
set_line a 4 "a line 4 by task"
g add $T/a.md
HEAD_X=$(g rev-parse HEAD)
STAGED_X=$(g diff --cached -- code.txt | sha256sum)
B_X=$(sum "$REPO/$T/b.md")
TIP=$(g rev-parse --verify -q "$CTX" || echo none)
wf context-commit -m "docs: card d" $T/d.md $T/a.md >/dev/null 2>&1
t_task_untouched() {
    [ "$TIP" != none ] &&
        [ "$(g rev-parse --verify -q "$CTX")" != "$TIP" ] &&
        [ "$(current)" = "feature/task-x" ] &&
        [ "$(g rev-parse HEAD)" = "$HEAD_X" ] &&
        [ ! -e "$REPO/$T/d.md" ] &&
        g diff --quiet HEAD -- $T/a.md &&
        g diff --cached --quiet -- $T/a.md
}
check new "context-commit on a task branch keeps its HEAD and branch, and returns the named paths to HEAD in the work tree and the index" t_task_untouched

t_task_others() {
    [ "$TIP" != none ] &&
        [ "$(g rev-parse --verify -q "$CTX")" != "$TIP" ] &&
        [ "$(g diff --cached -- code.txt | sha256sum)" = "$STAGED_X" ] &&
        [ "$(sum "$REPO/$T/b.md")" = "$B_X" ] &&
        [ "$(cat "$REPO/scratch.txt")" = "scratch" ]
}
check new "context-commit on a task branch leaves other staged, unstaged and untracked files as they were" t_task_others

t_task_to_ctx() {
    [ "$TIP" != none ] &&
        [ "$(g rev-parse "$CTX^")" = "$TIP" ] &&
        [ "$(subject "$CTX")" = "docs: card d" ] &&
        [ "$(names "$CTX")" = "$T/a.md $T/d.md " ] &&
        [ "$(g show "$CTX:$T/d.md")" = "$(printf 'title d\nnew card')" ] &&
        g show "$CTX:$T/a.md" | grep -qx "a line 2 by context" &&
        g show "$CTX:$T/a.md" | grep -qx "a line 4 by task" &&
        g show "$CTX:$T/a.md" | grep -qx "a line 8 by main"
}
check new "the change of a task branch lands on the context branch as an edit: earlier edits of the file stay, other files do not move" t_task_to_ctx

set_line a 2 "a line 2 by task, conflicting"
TIP=$(g rev-parse --verify -q "$CTX" || echo none)
wf context-commit -m "docs: conflict" $T/a.md >/dev/null 2>&1
RC=$?
t_conflict() {
    [ "$TIP" != none ] && [ "$RC" -ne 0 ] &&
        [ "$(g rev-parse "$CTX")" = "$TIP" ] &&
        grep -qx "a line 2 by task, conflicting" "$REPO/$T/a.md" &&
        [ "$(current)" = "feature/task-x" ] &&
        [ "$(g rev-parse HEAD)" = "$HEAD_X" ] &&
        [ "$(g diff --cached -- code.txt | sha256sum)" = "$STAGED_X" ] &&
        [ "$(sum "$REPO/$T/b.md")" = "$B_X" ] &&
        [ -f "$REPO/scratch.txt" ]
}
check new "from a task branch, an edit that does not apply on the context branch is refused and nothing changes" t_conflict
g checkout -q -- $T/a.md 2>/dev/null

rm -f -- "$REPO/$T/e.md"
wf context-commit -m "chore: close task e" -m "Closes-Task: e" $T/e.md >/dev/null 2>&1
t_delete() {
    g rev-parse --verify -q "$CTX" &&
        [ "$(names "$CTX")" = "$T/e.md " ] &&
        ! g cat-file -e "$CTX:$T/e.md" 2>/dev/null &&
        g log -1 --format=%B "$CTX" | grep -qx "Closes-Task: e" &&
        [ -f "$REPO/$T/e.md" ] &&
        g diff --quiet HEAD -- $T/e.md
}
check new "context-commit carries a deleted card and the Closes-Task trailer to the context branch" t_delete

# ---------------------------------------------------------------- UC2, UC9 by merge mode
# merged <ff|merge|rebase|squash>: a context branch with a pushed commit (card p) and
# an unpushed one (card f), merged by the hosting; the owner is on a task branch.
merged() {
    local mode="$1" out head
    setup "m-$mode"
    card p
    wf context-commit -m "docs: card p" $T/p.md >/dev/null 2>&1
    g push -q -u origin "$CTX" 2>/dev/null
    g switch -q -c feature/task-y origin/main 2>/dev/null
    card f
    wf context-commit -m "docs: card f" $T/f.md >/dev/null 2>&1
    if [ "$mode" = ff ]; then
        out=$(wf context-branch 2>&1)
        t_open() {
            [ "$out" = "$CTX" ] &&
                [ "$(subject "$CTX")" = "docs: card f" ] &&
                [ "$(g rev-parse "$CTX^")" = "$(g rev-parse "origin/$CTX")" ]
        }
        check new "after a push and before the merge the context branch stays open and takes new commits" t_open
    fi
    host "m-$mode"
    git -C "$HOST" fetch -q origin
    if [ "$mode" != ff ]; then
        echo other > "$HOST/other.txt"
        git -C "$HOST" add other.txt
        git -C "$HOST" commit -q -m "feat: other work"
    fi
    case "$mode" in
        ff) git -C "$HOST" merge -q --ff-only "origin/$CTX" ;;
        merge) git -C "$HOST" merge -q --no-ff -m "Merge $CTX" "origin/$CTX" ;;
        rebase) git -C "$HOST" cherry-pick "origin/main..origin/$CTX" ;;
        squash)
            git -C "$HOST" merge -q --squash "origin/$CTX" &&
                git -C "$HOST" commit -q -m "Context 2026-01-15"
            ;;
    esac >/dev/null 2>&1
    git -C "$HOST" push -q origin main 2>/dev/null
    out=$(wf context-branch 2>&1)
    t_finished() {
        [ "$out" = "$CTX-2" ] && ! g rev-parse --verify -q "refs/heads/$CTX-2"
    }
    check new "after a $mode merge the context branch is finished: context-branch names $CTX-2 and creates nothing" t_finished
    head=$(g rev-parse HEAD)
    card k
    wf context-commit -m "docs: card k" $T/k.md >/dev/null 2>&1
    t_carry() {
        g fetch -q origin 2>/dev/null
        g rev-parse --verify -q "$CTX-2" &&
            [ "$(current)" = "feature/task-y" ] &&
            [ "$(g rev-parse HEAD)" = "$head" ] &&
            [ ! -e "$REPO/$T/k.md" ] &&
            g merge-base --is-ancestor origin/main "$CTX-2" &&
            [ "$(g log --format=%s origin/main.."$CTX-2" | sort | tr '\n' ' ')" = "docs: card f docs: card k " ] &&
            g cat-file -e "$CTX-2:$T/f.md" &&
            g cat-file -e "$CTX-2:$T/k.md"
    }
    check new "after a $mode merge the next commit goes to a new branch from origin/main with the unpushed commit of the finished one" t_carry
}
merged ff
merged merge
merged rebase
merged squash

# ---------------------------------------------------------------- UC9 on the finished branch
setup r6
card p
wf context-commit -m "docs: card p" $T/p.md >/dev/null 2>&1
g push -q -u origin "$CTX" 2>/dev/null
card q
wf context-commit -m "docs: card q" $T/q.md >/dev/null 2>&1
host r6
git -C "$HOST" fetch -q origin
git -C "$HOST" merge -q --ff-only "origin/$CTX" >/dev/null 2>&1
git -C "$HOST" push -q origin main 2>/dev/null
echo dirty >> "$REPO/code.txt"
card r
wf context-commit -m "docs: card r" $T/r.md >/dev/null 2>&1
t_on_finished() {
    g fetch -q origin 2>/dev/null
    [ "$(current)" = "$CTX-2" ] &&
        g merge-base --is-ancestor origin/main "$CTX-2" &&
        [ "$(g log --format=%s origin/main.."$CTX-2" | sort | tr '\n' ' ')" = "docs: card q docs: card r " ] &&
        ! g diff --quiet -- code.txt
}
check new "context-commit on the finished context branch moves the owner to a new one with the unpushed commit" t_on_finished

# ---------------------------------------------------------------- finished by deletion
setup r4
g switch -q -c "$CTX" 2>/dev/null
set_line h 2 "h by context"
g commit -q -am "docs: card h"
g push -q -u origin "$CTX" 2>/dev/null
g push -q origin "$CTX:refs/heads/main" 2>/dev/null
g push -q origin ":refs/heads/$CTX" 2>/dev/null
OUT=$(wf context-branch 2>&1)
t_deleted_merged() {
    [ "$OUT" = "$CTX-2" ]
}
check new "a context branch merged and deleted on origin is finished: context-branch names $CTX-2" t_deleted_merged

setup r7
g switch -q -c "$CTX" 2>/dev/null
set_line h 2 "h by context"
g commit -q -am "docs: card h"
g push -q -u origin "$CTX" 2>/dev/null
g push -q origin ":refs/heads/$CTX" 2>/dev/null
g switch -q main
OUT=$(wf context-branch 2>&1)
t_deleted_closed() {
    [ "$OUT" = "$CTX-2" ]
}
check new "a context branch deleted on origin without a merge is finished: context-branch names $CTX-2" t_deleted_closed

# ---------------------------------------------------------------- names taken on origin
setup r8
host r8
git -C "$HOST" push -q origin "main:refs/heads/$CTX" 2>/dev/null
OUT=$(wf context-branch 2>&1)
t_remote_name() {
    [ "$OUT" = "$CTX-2" ] && [ -z "$(g for-each-ref refs/heads/feature/)" ]
}
check new "a name taken only on origin is skipped: context-branch names $CTX-2" t_remote_name
git -C "$HOST" push -q origin "main:refs/heads/$CTX-2" 2>/dev/null
OUT=$(wf context-branch 2>&1)
t_third_name() {
    [ "$OUT" = "$CTX-3" ]
}
check new "with $CTX and $CTX-2 taken, context-branch names $CTX-3" t_third_name

# ---------------------------------------------------------------- refusals
setup r2
g branch feature/context-2026-01-01 main
g branch feature/context-2026-01-02 main
g switch -q feature/context-2026-01-01
g commit -q --allow-empty -m "docs: one"
g switch -q feature/context-2026-01-02
g commit -q --allow-empty -m "docs: two"
g switch -q main
OUT=$(wf context-branch 2>&1)
RC=$?
t_two_open() {
    [ "$RC" -ne 0 ] &&
        grep -q "feature/context-2026-01-01" <<< "$OUT" &&
        grep -q "feature/context-2026-01-02" <<< "$OUT"
}
check new "context-branch refuses two open context branches and names both" t_two_open

setup r3
OUT_UP=$(wf context-branch 2>&1)
RC_UP=$?
g remote set-url origin "$TMP/missing.git"
set_line a 2 "a by offline"
OUT_DOWN=$(wf context-branch 2>&1)
RC_DOWN=$?
wf context-commit -m "docs: offline" $T/a.md >/dev/null 2>&1
RC_COMMIT=$?
t_offline() {
    [ "$RC_UP" -eq 0 ] && [ "$OUT_UP" = "$CTX" ] &&
        [ "$RC_DOWN" -ne 0 ] && grep -qi "origin" <<< "$OUT_DOWN" &&
        [ "$RC_COMMIT" -ne 0 ] &&
        [ "$(current)" = "main" ] &&
        [ -z "$(g for-each-ref refs/heads/feature/)" ] &&
        grep -qx "a by offline" "$REPO/$T/a.md"
}
check new "context-branch and context-commit refuse when origin does not answer, name origin and change nothing" t_offline

setup r9 local
OUT=$(wf context-branch 2>&1)
RC=$?
set_line a 2 "a by local"
OUT_COMMIT=$(wf context-commit -m "docs: local" $T/a.md 2>&1)
RC_COMMIT=$?
t_local() {
    [ "$RC" -ne 0 ] && grep -q "MERGE_MODE" <<< "$OUT" &&
        [ "$RC_COMMIT" -ne 0 ] && grep -q "MERGE_MODE" <<< "$OUT_COMMIT" &&
        [ "$(current)" = "main" ] &&
        [ -z "$(g for-each-ref refs/heads/feature/)" ] &&
        [ "$(g rev-parse main)" = "$(g rev-parse origin/main)" ] &&
        grep -qx "a by local" "$REPO/$T/a.md"
}
check new "in MERGE_MODE=local both commands refuse, name the mode and change nothing" t_local

# ---------------------------------------------------------------- kept behaviour
setup r5
g switch -q -c feature/context-2026-01-10 2>/dev/null
set_line h 3 "h merged"
g commit -q -am "docs: card h"
g push -q -u origin feature/context-2026-01-10 2>/dev/null
g push -q origin feature/context-2026-01-10:refs/heads/main 2>/dev/null
g switch -q main
t_finish() {
    wf finish-merge feature/context-2026-01-10 main &&
        ! g rev-parse --verify -q refs/heads/feature/context-2026-01-10 &&
        [ "$(g rev-parse main)" = "$(g rev-parse origin/main)" ]
}
check keep "finish-merge deletes a merged context branch and updates main" t_finish

t_layers() {
    local f
    for f in scripts/workflow.sh skills/commit/SKILL.md skills/close/SKILL.md \
        rules/branching.md skills/roadmap/SKILL.md skills/summary/SKILL.md \
        skills/lead/SKILL.md; do
        # The root names template/WORKFLOW.md, the template names WORKFLOW.md.
        cmp -s <(sed 's#template/WORKFLOW\.md#WORKFLOW.md#g' "$ROOT/.claude/$f") \
            <(sed 's#template/WORKFLOW\.md#WORKFLOW.md#g' "$ROOT/template/.claude/$f") || return 1
    done
}
check keep "workflow.sh, the rule and the skills are the same in the root and in template/" t_layers

t_update_branch() {
    grep -q 'feature/workflow-update-' "$ROOT/template/WORKFLOW.md"
}
check keep "the workflow update keeps its own branch feature/workflow-update-<date>" t_update_branch

# ---------------------------------------------------------------- texts
t_test_in_check() {
    local conf files f
    conf=$(grep '^RUNNER_CHECK=' "$ROOT/.claude/workflow.conf")
    files=$(grep -oE 'scripts/tests/[A-Za-z0-9_.-]+' <<< "$conf")
    for f in $files; do
        [ -f "$ROOT/$f" ] && grep -q 'context-commit' "$ROOT/$f" && return 0
    done
    return 1
}
check new "RUNNER_CHECK runs a test of context-commit" t_test_in_check

t_rule() {
    grep -q 'feature/context-' "$ROOT/.claude/rules/branching.md" &&
        ! grep -q 'A change without a card gets its own branch' "$ROOT/.claude/rules/branching.md"
}
check new "branching.md sends a change without a card to the context branch" t_rule

t_commit_skill() {
    grep -q 'context-commit' "$ROOT/.claude/skills/commit/SKILL.md"
}
check new "/commit uses context-commit" t_commit_skill

t_close_skill() {
    grep '^argument-hint:' "$ROOT/.claude/skills/close/SKILL.md" | grep -qi 'branch' &&
        grep -qiE 'context branch|feature/context-|context-branch' "$ROOT/.claude/skills/close/SKILL.md"
}
check new "/close takes a branch argument and knows the context branch" t_close_skill

t_others() {
    # feature/summary-<date> stays only for MERGE_MODE=local.
    ! grep 'feature/summary-' "$ROOT/.claude/skills/summary/SKILL.md" | grep -qv 'local' &&
        grep -qiE 'context branch|feature/context-|context-commit' "$ROOT/.claude/skills/summary/SKILL.md" &&
        grep -qiE 'context branch|feature/context-|context-commit' "$ROOT/.claude/skills/roadmap/SKILL.md" &&
        grep -qiE 'context branch|feature/context-' "$ROOT/.claude/skills/lead/SKILL.md" &&
        grep -qiE 'context branch|context-commit' "$ROOT/template/WORKFLOW.md"
}
check new "/summary, /roadmap, /lead and WORKFLOW.md use the context branch" t_others

[ "$FAILS" -eq 0 ]
