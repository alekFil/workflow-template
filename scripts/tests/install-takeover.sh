#!/bin/bash
# Checks the take-over and the update next to a documentation site and on a task
# branch: the place of ADRs and the product, the base of the update branch,
# status.md out of the index. Kept from the acceptance of install-takeover-gaps.
# Usage: bash scripts/tests/install-takeover.sh
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="$ROOT/scripts/install.sh"
STATUS=0
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-install-takeover-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_CEILING_DIRECTORIES="$TMP"
unset WT_PROFILE WT_NAME WT_REMOTE WT_CODE_REPO WT_UPSTREAM_REPO WT_UPSTREAM_BRANCH \
    WT_COMM_LANG WT_CONTEXT_LANG WT_CODE_LANG WT_HIDE_FILES WT_HIDE_COMMITS WT_COMMIT \
    WT_BRANCH_MODEL WT_MERGE_MODE WT_REF WT_DECISIONS_DIR WT_PRODUCT_FILE

say() { # say <ok|fail> <new|keep> <text>
    if [ "$1" != ok ]; then echo "FAIL: $3" >&2; STATUS=1; fi
}
# result <new|keep> <text>: by $WHY – empty means the check passed.
result() {
    if [ -z "$WHY" ]; then say ok "$1" "$2"; else say fail "$1" "$2"; echo "    $WHY" >&2; fi
}
why() { [ -n "$WHY" ] || WHY="$1"; }

# new_repo <name>: an empty repository on main with one commit.
new_repo() {
    REPO="$TMP/$1"
    git init -q -b main "$REPO"
    echo "code" > "$REPO/main.py"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm init
}
# v1_workflow: an older workflow without workflow.conf and without the manifest.
v1_workflow() {
    mkdir -p "$REPO/.claude/skills/meta" "$REPO/.context"
    echo "meta" > "$REPO/.claude/skills/meta/cc-commit.md"
    echo "v1 claude" > "$REPO/CLAUDE.md"
    echo "old status" > "$REPO/.context/status.md"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm "v1 workflow"
}
# site <generator file>: a documentation site in docs/.
site() {
    mkdir -p "$REPO/docs"
    echo "# Site" > "$REPO/docs/index.md"
    echo "site_name: demo" > "$REPO/$1"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm "docs site"
}
# run [VAR=value]... [-- args]: install.sh of the checkout in $REPO, without a
# terminal and without input. Exit code – RC, output – LOG.
run() {
    local envs=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do envs+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    LOG="$TMP/log.$RANDOM"
    RC=0
    (
        cd "$REPO" || exit 1
        perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' \
            env WT_SOURCE="$ROOT" "${envs[@]}" bash "$INSTALLER" "$@" </dev/null
    ) > "$LOG" 2>&1 || RC=$?
}
snapshot() {
    (cd "$REPO" && find . -path ./.git -prune -o -print | LC_ALL=C sort \
        && git status --porcelain && git for-each-ref --format='%(refname) %(objectname)') | cksum
}
conf_is() { grep -qx "$1" "$REPO/.claude/workflow.conf" 2>/dev/null; }
tail_log() { tail -5 "$LOG" | tr '\n' ' '; }

# --- The place of ADRs and the product ---

WHY=""
new_repo site-yes
v1_workflow
site mkdocs.yml
BEFORE=$(snapshot)
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -ne 0 ] || why "the take-over went on without the place of ADRs"
grep -q WT_DECISIONS_DIR "$LOG" || why "the error does not name WT_DECISIONS_DIR: $(tail_log)"
grep -q WT_PRODUCT_FILE "$LOG" || why "the error does not name WT_PRODUCT_FILE"
[ "$(snapshot)" = "$BEFORE" ] || why "the project changed"
result new "take-over --yes next to mkdocs.yml stops and names WT_DECISIONS_DIR and WT_PRODUCT_FILE"

WHY=""
for gen in zensical.toml docusaurus.config.js; do
    new_repo "site-$gen"
    v1_workflow
    site "$gen"
    BEFORE=$(snapshot)
    run WT_NAME=demo -- --take-over --yes .claude/skills/meta
    [ "$RC" -ne 0 ] || why "$gen: the take-over went on without the place of ADRs"
    grep -q WT_DECISIONS_DIR "$LOG" || why "$gen: the error does not name WT_DECISIONS_DIR: $(tail_log)"
    [ "$(snapshot)" = "$BEFORE" ] || why "$gen: the project changed"
done
result new "take-over --yes next to zensical.toml or docusaurus.config.js stops and names WT_DECISIONS_DIR"

# conf_workflow <conf lines>: an older workflow with its own workflow.conf.
conf_workflow() {
    mkdir -p "$REPO/.claude/skills/meta"
    echo "meta" > "$REPO/.claude/skills/meta/cc-commit.md"
    printf '%s\n' "PROFILE=project" "BRANCH_MODEL=trunk" "MERGE_MODE=local" "$@" > "$REPO/.claude/workflow.conf"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm "older workflow"
}

WHY=""
new_repo own-conf-vars
conf_workflow DECISIONS_DIR=handbook/adr
site mkdocs.yml
run WT_NAME=demo WT_DECISIONS_DIR=other/adr WT_PRODUCT_FILE=p.md -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
conf_is DECISIONS_DIR=handbook/adr || why "the project value DECISIONS_DIR=handbook/adr is lost"
grep -q '^DECISIONS_DIR=other/adr' "$REPO/.claude/workflow.conf" && why "WT_DECISIONS_DIR overrode the project value"
conf_is PRODUCT_FILE=p.md || why "workflow.conf misses PRODUCT_FILE=p.md from WT_PRODUCT_FILE"
[ ! -e "$REPO/docs/decisions" ] || why "docs/decisions is created in the site"
[ ! -e "$REPO/docs/product.md" ] || why "docs/product.md is created in the site"
result new "take-over keeps DECISIONS_DIR of the project and takes only the missing PRODUCT_FILE from WT_*"

WHY=""
new_repo own-conf-both
conf_workflow DECISIONS_DIR=handbook/adr PRODUCT_FILE=handbook/product.md
site mkdocs.yml
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over stopped though workflow.conf names both places: $(tail_log)"
conf_is DECISIONS_DIR=handbook/adr || why "DECISIONS_DIR of the project is lost"
conf_is PRODUCT_FILE=handbook/product.md || why "PRODUCT_FILE of the project is lost"
result keep "take-over next to a site goes on when workflow.conf of the project names both places"

WHY=""
new_repo site-vars
v1_workflow
site mkdocs.yml
run WT_NAME=demo WT_DECISIONS_DIR=.context/decisions WT_PRODUCT_FILE=.context/product.md \
    -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
conf_is DECISIONS_DIR=.context/decisions || why "workflow.conf misses DECISIONS_DIR=.context/decisions"
conf_is PRODUCT_FILE=.context/product.md || why "workflow.conf misses PRODUCT_FILE=.context/product.md"
[ -f "$REPO/.context/decisions/README.md" ] || why "no .context/decisions/README.md"
[ -f "$REPO/.context/product.md" ] || why "no .context/product.md"
[ ! -e "$REPO/docs/decisions" ] || why "docs/decisions is created in the site"
[ ! -e "$REPO/docs/product.md" ] || why "docs/product.md is created in the site"
[ "$(cat "$REPO/docs/index.md" 2>/dev/null)" = "# Site" ] || why "docs/index.md changed"
[ -z "$(git -C "$REPO" status --porcelain)" ] || why "the take-over left uncommitted files"
result new "take-over with WT_DECISIONS_DIR and WT_PRODUCT_FILE puts ADRs and the product there, not in docs/"

WHY=""
new_repo plain-site-yes
site mkdocs.yml
BEFORE=$(snapshot)
run WT_NAME=demo -- --yes
[ "$RC" -ne 0 ] || why "the installation went on without the place of ADRs"
grep -q WT_DECISIONS_DIR "$LOG" || why "the error does not name WT_DECISIONS_DIR: $(tail_log)"
[ "$(snapshot)" = "$BEFORE" ] || why "the project changed"
result new "installation --yes next to mkdocs.yml stops and names WT_DECISIONS_DIR"

WHY=""
new_repo plain-site-vars
site mkdocs.yml
run WT_NAME=demo WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=PRODUCT.md -- --yes
[ "$RC" -eq 0 ] || why "the installation failed: $(tail_log)"
conf_is DECISIONS_DIR=adr || why "workflow.conf misses DECISIONS_DIR=adr"
conf_is PRODUCT_FILE=PRODUCT.md || why "workflow.conf misses PRODUCT_FILE=PRODUCT.md"
[ -f "$REPO/adr/README.md" ] || why "no adr/README.md"
[ -f "$REPO/PRODUCT.md" ] || why "no PRODUCT.md"
[ ! -e "$REPO/docs/decisions" ] || why "docs/decisions is created in the site"
[ ! -e "$REPO/docs/product.md" ] || why "docs/product.md is created in the site"
result new "installation with WT_DECISIONS_DIR and WT_PRODUCT_FILE puts ADRs and the product there"

WHY=""
new_repo bad-path
BEFORE=$(snapshot)
run WT_NAME=demo WT_DECISIONS_DIR=../outside -- --yes
[ "$RC" -ne 0 ] || why "the installation took WT_DECISIONS_DIR=../outside"
grep -q WT_DECISIONS_DIR "$LOG" || why "the error does not name WT_DECISIONS_DIR: $(tail_log)"
[ "$(snapshot)" = "$BEFORE" ] || why "the project changed"
[ ! -e "$TMP/outside" ] || why "a folder outside the project is created"
run WT_NAME=demo WT_PRODUCT_FILE="$TMP/product.md" -- --yes
[ "$RC" -ne 0 ] || why "the installation took an absolute WT_PRODUCT_FILE"
grep -q WT_PRODUCT_FILE "$LOG" || why "the error does not name WT_PRODUCT_FILE: $(tail_log)"
[ "$(snapshot)" = "$BEFORE" ] || why "the project changed"
run WT_NAME=demo WT_DECISIONS_DIR=docs/../../outside -- --yes
[ "$RC" -ne 0 ] || why "the installation took WT_DECISIONS_DIR=docs/../../outside"
[ "$(snapshot)" = "$BEFORE" ] || why "the project changed"
result new "a path with .. or an absolute path stops the installation and names the variable"

WHY=""
new_repo no-site
v1_workflow
mkdir -p "$REPO/docs" && echo "notes" > "$REPO/docs/notes.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "docs without a site"
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
conf_is DECISIONS_DIR=docs/decisions || why "workflow.conf misses DECISIONS_DIR=docs/decisions"
conf_is PRODUCT_FILE=docs/product.md || why "workflow.conf misses PRODUCT_FILE=docs/product.md"
[ -f "$REPO/docs/decisions/README.md" ] || why "no docs/decisions/README.md"
[ -f "$REPO/docs/product.md" ] || why "no docs/product.md"
result keep "take-over without a site generator keeps docs/decisions and docs/product.md"

WHY=""
new_repo plain-no-site
run WT_NAME=demo -- --yes
[ "$RC" -eq 0 ] || why "the installation failed: $(tail_log)"
conf_is DECISIONS_DIR=docs/decisions || why "workflow.conf misses DECISIONS_DIR=docs/decisions"
[ -f "$REPO/docs/decisions/README.md" ] || why "no docs/decisions/README.md"
[ -f "$REPO/docs/product.md" ] || why "no docs/product.md"
result keep "installation without a site generator keeps docs/decisions and docs/product.md"

WHY=""
new_repo contribution-site
site mkdocs.yml
run WT_NAME=demo WT_PROFILE=contribution WT_UPSTREAM_REPO=https://example.com/lib.git -- --yes
[ "$RC" -eq 0 ] || why "contribution next to a site failed: $(tail_log)"
conf_is DECISIONS_DIR=none || why "contribution: DECISIONS_DIR is not none"
conf_is PRODUCT_FILE=none || why "contribution: PRODUCT_FILE is not none"
result keep "contribution next to a site: no question, DECISIONS_DIR and PRODUCT_FILE stay none"

WHY=""
new_repo own-oss-product
run WT_NAME=demo WT_PROFILE=own-oss WT_PRODUCT_FILE=notes/product.md -- --yes
[ "$RC" -eq 0 ] || why "own-oss failed: $(tail_log)"
conf_is PRODUCT_FILE=notes/product.md || why "own-oss: workflow.conf misses PRODUCT_FILE=notes/product.md"
conf_is DECISIONS_DIR=code/docs/decisions || why "own-oss: DECISIONS_DIR is not code/docs/decisions"
[ -f "$REPO/notes/product.md" ] || why "own-oss: no notes/product.md"
result new "own-oss takes WT_PRODUCT_FILE and keeps DECISIONS_DIR=code/docs/decisions"

# --- The base of the update branch ---

WHY=""
new_repo task-branch
v1_workflow
echo "main to-do" > "$REPO/.context/to-do.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "to-do"
# origin is ahead of main: with MERGE_MODE=local the base is the local main.
git init -q --bare "$TMP/task-origin.git"
git -C "$REPO" remote add origin "$TMP/task-origin.git"
git -C "$REPO" push -q origin main
git clone -q "$TMP/task-origin.git" "$TMP/task-origin-other"
echo "remote only" > "$TMP/task-origin-other/remote.txt"
git -C "$TMP/task-origin-other" add -A && git -C "$TMP/task-origin-other" commit -qm "remote only"
git -C "$TMP/task-origin-other" push -q origin main
git -C "$REPO" switch -q -c feature/some-task
echo "task work" > "$REPO/task.txt"
echo "task to-do" > "$REPO/.context/to-do.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "task work"
TASK_TIP=$(git -C "$REPO" rev-parse feature/some-task)
MAIN_TIP=$(git -C "$REPO" rev-parse main)
run WT_NAME=demo WT_BRANCH_MODEL=trunk WT_MERGE_MODE=local -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
UPDATE=$(git -C "$REPO" for-each-ref --format='%(refname:short)' 'refs/heads/feature/workflow-update-*' | head -1)
[ -n "$UPDATE" ] || why "no update branch"
if [ -n "$UPDATE" ]; then
    [ "$(git -C "$REPO" rev-parse "$UPDATE^")" = "$MAIN_TIP" ] \
        || why "the update branch does not start at main"
    [ "$(git -C "$REPO" rev-list --count "main..$UPDATE")" = 1 ] || why "not one commit over main"
    git -C "$REPO" cat-file -e "$UPDATE:task.txt" 2>/dev/null \
        && why "the update branch carries the work of the task"
    git -C "$REPO" cat-file -e "$UPDATE:.claude/skills/meta/cc-commit.md" 2>/dev/null \
        && why "the old path is not deleted on the update branch"
    [ "$(git -C "$REPO" show "$UPDATE:.context/to-do.md" 2>/dev/null)" = "main to-do" ] \
        || why "the update branch takes a file of the task branch"
fi
[ "$(git -C "$REPO" rev-parse feature/some-task)" = "$TASK_TIP" ] || why "the task branch moved"
grep -Eq 'workflow-update.*main|main.*workflow-update' "$LOG" || why "the report does not name main as the base"
result new "take-over on a task branch starts the update branch at main, without the task commits"

WHY=""
new_repo origin-ahead-src
v1_workflow
git init -q --bare "$TMP/origin-ahead.git"
git -C "$REPO" remote add origin "$TMP/origin-ahead.git"
git -C "$REPO" push -q origin main
git clone -q "$TMP/origin-ahead.git" "$TMP/origin-ahead-other"
echo "merged elsewhere" > "$TMP/origin-ahead-other/merged.txt"
git -C "$TMP/origin-ahead-other" add -A && git -C "$TMP/origin-ahead-other" commit -qm "merged elsewhere"
git -C "$TMP/origin-ahead-other" push -q origin main
ORIGIN_TIP=$(git -C "$TMP/origin-ahead-other" rev-parse HEAD)
run WT_NAME=demo WT_BRANCH_MODEL=trunk WT_MERGE_MODE=pr -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
UPDATE=$(git -C "$REPO" for-each-ref --format='%(refname:short)' 'refs/heads/feature/workflow-update-*' | head -1)
[ -n "$UPDATE" ] || why "no update branch"
if [ -n "$UPDATE" ]; then
    [ "$(git -C "$REPO" rev-parse "$UPDATE^" 2>/dev/null)" = "$ORIGIN_TIP" ] \
        || why "the update branch does not start at origin/main"
fi
result new "with MERGE_MODE=pr the update branch starts at origin/main after a fetch"

WHY=""
new_repo dev-model
v1_workflow
git -C "$REPO" switch -q -c dev
echo "only on dev" > "$REPO/dev.txt"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "only on dev"
DEV_TIP=$(git -C "$REPO" rev-parse dev)
git -C "$REPO" switch -q -c feature/dev-task
echo "task work" > "$REPO/task.txt"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "task work"
run WT_NAME=demo WT_BRANCH_MODEL=dev WT_MERGE_MODE=local -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
UPDATE=$(git -C "$REPO" for-each-ref --format='%(refname:short)' 'refs/heads/feature/workflow-update-*' | head -1)
[ -n "$UPDATE" ] || why "no update branch"
if [ -n "$UPDATE" ]; then
    [ "$(git -C "$REPO" rev-parse "$UPDATE^")" = "$DEV_TIP" ] || why "the update branch does not start at dev"
    git -C "$REPO" cat-file -e "$UPDATE:task.txt" 2>/dev/null && why "the update branch carries the work of the task"
fi
result new "with BRANCH_MODEL=dev the update branch starts at dev"

WHY=""
new_repo update-task-branch
run WT_NAME=demo WT_COMMIT=y -- --yes
[ "$RC" -eq 0 ] || why "the installation failed: $(tail_log)"
mkdir -p "$TMP/new-template"
cp -a "$ROOT/template" "$ROOT/scripts" "$TMP/new-template/"
echo "New template line." >> "$TMP/new-template/template/.claude/skills/close/SKILL.md"
git -C "$REPO" switch -q -c feature/other-task
echo "task work" > "$REPO/task.txt"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "task work"
TASK_TIP=$(git -C "$REPO" rev-parse HEAD)
MAIN_TIP=$(git -C "$REPO" rev-parse main)
run WT_SOURCE="$TMP/new-template" -- --yes
[ "$RC" -eq 0 ] || why "the update failed: $(tail_log)"
UPDATE=$(git -C "$REPO" for-each-ref --format='%(refname:short)' 'refs/heads/feature/workflow-update-*' | head -1)
[ -n "$UPDATE" ] || why "no update branch"
if [ -n "$UPDATE" ]; then
    [ "$(git -C "$REPO" rev-parse "$UPDATE^")" = "$MAIN_TIP" ] \
        || why "the update branch does not start at main"
    git -C "$REPO" cat-file -e "$UPDATE:task.txt" 2>/dev/null \
        && why "the update branch carries the work of the task"
    git -C "$REPO" show "$UPDATE:.claude/skills/close/SKILL.md" 2>/dev/null | grep -q "New template line." \
        || why "the update branch misses the new template"
fi
[ "$(git -C "$REPO" rev-parse feature/other-task)" = "$TASK_TIP" ] || why "the task branch moved"
result new "an update on a task branch starts the update branch at main"

WHY=""
new_repo on-main
v1_workflow
MAIN_TIP=$(git -C "$REPO" rev-parse main)
run WT_NAME=demo WT_BRANCH_MODEL=trunk WT_MERGE_MODE=local -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
UPDATE=$(git -C "$REPO" branch --show-current)
case "$UPDATE" in feature/workflow-update-*) ;; *) why "not on an update branch: $UPDATE" ;; esac
[ "$(git -C "$REPO" rev-parse HEAD^)" = "$MAIN_TIP" ] || why "the update branch does not start at main"
[ "$(git -C "$REPO" rev-parse main)" = "$MAIN_TIP" ] || why "main moved"
result keep "take-over on main: an update branch with one commit over main"

# --- status.md ---

WHY=""
new_repo status
v1_workflow
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
[ -z "$(git -C "$REPO" ls-files .context/status.md)" ] || why ".context/status.md is still in the index"
git -C "$REPO" cat-file -e HEAD:.context/status.md 2>/dev/null && why ".context/status.md is in the commit"
[ -f "$REPO/.context/status.md" ] || why ".context/status.md is deleted from the disk"
git -C "$REPO" check-ignore -q .context/status.md || why ".context/status.md is not ignored"
result new "take-over takes .context/status.md out of git and leaves it on the disk"

# --- .claude/settings.json: the handoff hook and the threshold ---

M_REL=.claude/workflow-template/manifest
WINDOW_LINE="installer-key autoCompactWindow .claude/settings.json"
# settings_is <python>: python asserts about "data" – the parsed settings.json – and
# "root" – .claude/settings.json of this repository.
settings_is() {
    python3 -c 'import json, sys
data = json.load(open(sys.argv[2]))
root = json.load(open(sys.argv[3]))
exec(sys.argv[1])' "$1" "$REPO/.claude/settings.json" "$ROOT/.claude/settings.json" 2>/dev/null
}

WHY=""
new_repo settings-own
v1_workflow
echo '{"model": "opus"}' > "$REPO/.claude/settings.json"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "own settings"
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
settings_is 'assert data == {"model": "opus", **root}, data' || why "the hook and the threshold are not added, or a key is lost"
grep -q ".claude/settings.json: added the SessionStart handoff hook" "$LOG" || why "the summary does not name settings.json"
grep -qxF "$WINDOW_LINE" "$REPO/$M_REL" || why "the manifest does not record the threshold"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO/$M_REL" && why "the project settings.json went into the manifest"
[ -z "$(git -C "$REPO" status --porcelain)" ] || why "the take-over left uncommitted files"
result new "take-over adds the hook and the threshold to settings.json of the project and names it"

WHY=""
new_repo settings-new
v1_workflow
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
cmp -s "$REPO/.claude/settings.json" "$ROOT/.claude/settings.json" || why "settings.json is not created"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO/$M_REL" || why "the created settings.json is not in the manifest"
result new "take-over creates settings.json when the project has none"

WHY=""
new_repo settings-old-path
v1_workflow
echo '{"model": "opus"}' > "$REPO/.claude/settings.json"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "own settings"
run WT_NAME=demo -- --take-over --yes .claude/skills/meta .claude/settings.json
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
cmp -s "$REPO/.claude/settings.json" "$ROOT/.claude/settings.json" || why "the deleted old settings.json came back"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO/$M_REL" || why "the new settings.json is not in the manifest"
result new "take-over with settings.json among the old paths writes a new file of the installer"

WHY=""
new_repo settings-broken
v1_workflow
echo '{ broken' > "$REPO/.claude/settings.json"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "own settings"
run WT_NAME=demo -- --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "the take-over failed: $(tail_log)"
[ "$(cat "$REPO/.claude/settings.json")" = '{ broken' ] || why "settings.json that is not JSON changed"
grep -q "Add the hook and the compaction threshold by hand" "$LOG" || why "the summary does not ask for the hook by hand"
result new "take-over keeps settings.json that is not JSON and asks for the hook by hand"

[ "$STATUS" -eq 0 ] || exit 1
echo "OK: install-takeover"
