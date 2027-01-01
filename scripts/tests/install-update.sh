#!/bin/bash
# Checks the install manifest, the update mode of install.sh, uninstall.sh with the
# manifest and workflow.sh update.
# Usage: bash scripts/tests/install-update.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="$ROOT/scripts/install.sh"
UNINSTALLER="$ROOT/scripts/uninstall.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-install-update-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
TODAY=$(date +%Y-%m-%d)
UPDATE_BRANCH="feature/workflow-update-$TODAY"

FAILED=0
fail() { echo "FAIL: $CASE: $1" >&2; FAILED=1; }

new_repo() {
    CASE="$1"
    REPO_DIR="$TMP/$1"
    git init -q -b main "$REPO_DIR"
}

# run_in_repo <expected exit: ok|fail> <command>...: stdin goes to the command, without
# a terminal (setsid), so the scripts read answers from stdin. Output – $LOG.
run_in_repo() {
    local expect="$1" rc=0
    shift
    LOG="$TMP/$CASE.$RANDOM.log"
    (
        cd "$REPO_DIR" || exit 1
        # A pipe: the scripts reopen /dev/stdin, and a reopened file starts over.
        cat | perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' "$@"
    ) > "$LOG" 2>&1 || rc=$?
    if [ "$expect" = ok ] && [ "$rc" -ne 0 ]; then
        cat "$LOG" >&2; fail "command failed: $*"
    elif [ "$expect" = fail ] && [ "$rc" -eq 0 ]; then
        cat "$LOG" >&2; fail "command should fail: $*"
    fi
    return 0
}

# install_from <source> <answer>...
install_from() {
    local src="$1"
    shift
    answers "$@"
    run_in_repo ok env WT_SOURCE="$src" bash "$INSTALLER" < "$TMP/answers.txt"
}

# answers <answer>...: one answer per line in $TMP/answers. A file, not a pipe: a
# pipe would run the helpers in a subshell and lose LOG and FAILED.
answers() { printf '%s\n' "$@" > "$TMP/answers.txt"; }

# update_from <source> <ok|fail> [args] – answers come from stdin of the caller.
update_from() {
    local src="$1" expect="$2"
    shift 2
    run_in_repo "$expect" env WT_SOURCE="$src" bash "$INSTALLER" "$@"
}

expect_log() { grep -qF -- "$1" "$LOG" || { cat "$LOG" >&2; fail "output misses: $1"; }; }
expect_file() { [ "$(cat "$REPO_DIR/$1" 2>/dev/null)" = "$2" ] || fail "$1: unexpected content"; }
expect_missing() { [ ! -e "$REPO_DIR/$1" ] || fail "$1 should not exist"; }
expect_same() { cmp -s "$REPO_DIR/$1" "$2" || fail "$1 differs from $2"; }
git_in() { git -C "$REPO_DIR" "$@"; }
head_branch() { git_in branch --show-current; }

# Profile, name, remote, language, hide files, hide commits, commit, branches, merge,
# confirmation.
ANSWERS=(project demo "" one n n y trunk local y)

# --- A changed template: the "new version" of the template ---
NEW="$TMP/src-new"
mkdir -p "$NEW"
cp -a "$ROOT/template" "$NEW/template"
cp -a "$ROOT/scripts" "$NEW/scripts"
T="$NEW/template"
echo "new version" >> "$T/.claude/skills/commit/SKILL.md"
echo "new version" >> "$T/.claude/skills/close/SKILL.md"
echo "new version" >> "$T/.claude/skills/dev/SKILL.md"
rm "$T/.claude/rules/no-dead-code.md" "$T/.claude/rules/profiles.md"
echo "new rule" > "$T/.claude/rules/new-rule.md"
echo "template version" > "$T/.claude/rules/taken.md"
echo "New template line." >> "$T/CLAUDE.md"
printf '\n# A new setting.\n# Second line of its comment.\nNEW_KEY=template-default\n' >> "$T/.claude/workflow.conf"
echo ".cache/" >> "$T/.gitignore"

# --- Installation writes the manifest and keeps the WORKFLOW.md table ---
new_repo install
install_from "$ROOT" "${ANSWERS[@]}"
M="$REPO_DIR/.claude/workflow-template/manifest"
[ -f "$M" ] || fail "no manifest"
grep -qx 'answer PROJECT_NAME demo' "$M" || fail "manifest misses the project name"
grep -qx 'answer PROFILE project' "$M" || fail "manifest misses the profile"
grep -q '^file [0-9a-f]* WORKFLOW.md$' "$M" || fail "manifest misses WORKFLOW.md"
grep -q '^file [0-9a-f]* .claude/scripts/workflow.sh$' "$M" || fail "manifest misses workflow.sh"
grep -q ' .claude/workflow.conf$' "$M" && fail "workflow.conf belongs to the project"
grep -q ' CLAUDE.md$' "$M" && fail "CLAUDE.md belongs to the project"
[ "$(grep -c '{PROJECT_NAME}' "$REPO_DIR/WORKFLOW.md")" -gt 0 ] || fail "WORKFLOW.md table lost its placeholders"
grep -q '^# demo ' "$REPO_DIR/CLAUDE.md" || fail "CLAUDE.md is not filled"
[ -z "$(git_in status --porcelain)" ] || fail "the initial commit misses files"

# --- Nothing to update ---
CASE=nothing
update_from "$ROOT" ok </dev/null
expect_log "Nothing to update"
[ "$(head_branch)" = main ] || fail "a branch was created"
git_in show-ref --verify --quiet "refs/heads/$UPDATE_BRANCH" && fail "the update branch exists"

# --- Dirty tree: refused ---
CASE=dirty
echo "x" > "$REPO_DIR/untracked.txt"
update_from "$NEW" fail </dev/null
expect_log "working tree has changes"
rm "$REPO_DIR/untracked.txt"
[ "$(head_branch)" = main ] || fail "a branch was created"

# --- Update with --yes ---
new_repo update
install_from "$ROOT" "${ANSWERS[@]}"
# Local changes after the installation.
echo "my change" >> "$REPO_DIR/.claude/skills/commit/SKILL.md"   # template changed too
echo "my change" >> "$REPO_DIR/.claude/skills/record/SKILL.md"   # template did not
echo "my change" >> "$REPO_DIR/.claude/rules/profiles.md"        # template removed it
echo "project version" > "$REPO_DIR/.claude/rules/taken.md"      # same name as a new file
echo "project rule" > "$REPO_DIR/.claude/rules/project-workflow.md"
echo "my line" >> "$REPO_DIR/CLAUDE.md"
echo "my-ignore/" >> "$REPO_DIR/.gitignore"
git_in add -A && git_in commit -qm "project changes"
OLD_CLAUDE=$(cat "$REPO_DIR/CLAUDE.md")
OLD_CONF_BRANCH=$(grep '^BRANCH_MODEL=' "$REPO_DIR/.claude/workflow.conf")

update_from "$NEW" ok --yes </dev/null
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "not on $UPDATE_BRANCH"
[ "$(git_in rev-list --count main.."$UPDATE_BRANCH")" = 1 ] || fail "the update is not one commit"
[ -z "$(git_in status --porcelain)" ] || fail "the update left uncommitted changes"
expect_same .claude/skills/close/SKILL.md "$T/.claude/skills/close/SKILL.md"
grep -q "my change" "$REPO_DIR/.claude/skills/commit/SKILL.md" || fail "--yes replaced a changed file"
grep -q "new version" "$REPO_DIR/.claude/skills/commit/SKILL.md" && fail "--yes took the new version"
grep -q "my change" "$REPO_DIR/.claude/skills/record/SKILL.md" || fail "a changed file was replaced"
expect_missing .claude/rules/no-dead-code.md
grep -q "my change" "$REPO_DIR/.claude/rules/profiles.md" || fail "a changed removed file was deleted"
expect_file .claude/rules/new-rule.md "new rule"
expect_file .claude/rules/taken.md "project version"
expect_file .claude/rules/project-workflow.md "project rule"
expect_file CLAUDE.md "$OLD_CLAUDE"
expect_log "+New template line."
expect_log ".claude/skills/commit/SKILL.md"
expect_log "Not added – a project file has the same name:"
grep -qx "$OLD_CONF_BRANCH" "$REPO_DIR/.claude/workflow.conf" || fail "a project setting changed"
grep -qx 'NEW_KEY=template-default' "$REPO_DIR/.claude/workflow.conf" || fail "the new key is missing"
grep -qx '# Second line of its comment.' "$REPO_DIR/.claude/workflow.conf" || fail "the comment of the new key is missing"
[ "$(grep -c '^# workflow-template:start$' "$REPO_DIR/.gitignore")" = 1 ] || fail ".gitignore has more than one block"
sed -n '/^# workflow-template:start$/,/^# workflow-template:end$/p' "$REPO_DIR/.gitignore" | grep -qx '.cache/' \
    || fail "the new .gitignore line is not in the block"
grep -qx 'my-ignore/' "$REPO_DIR/.gitignore" || fail "a project .gitignore line was lost"
M="$REPO_DIR/.claude/workflow-template/manifest"
grep -q ' .claude/rules/new-rule.md$' "$M" || fail "the new file is not in the manifest"
grep -q ' .claude/rules/no-dead-code.md$' "$M" && fail "the deleted file is still in the manifest"
grep -q ' .claude/rules/profiles.md$' "$M" && fail "the kept removed file is still in the manifest"
grep -q ' .claude/rules/taken.md$' "$M" && fail "the project file went into the manifest"
grep -q "New template line." "$REPO_DIR/.claude/workflow-template/CLAUDE.md.installed" \
    || fail "the installed CLAUDE.md copy is not updated"

# A second update right on the update branch: nothing to do, and the existing
# branch of the first run is not an error.
CASE=update-again-on-branch
update_from "$NEW" ok --yes </dev/null
expect_log "Nothing to update"
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "the branch changed"

# A second update of the same version: the answers were taken, nothing to do.
CASE=update-again
git_in checkout -q main && git_in merge -q --ff-only "$UPDATE_BRANCH" && git_in branch -q -D "$UPDATE_BRANCH"
update_from "$NEW" ok </dev/null
expect_log "Nothing to update"

# --- Branch name taken: refused ---
new_repo branch-taken
install_from "$ROOT" "${ANSWERS[@]}"
git_in branch "$UPDATE_BRANCH"
update_from "$NEW" fail --yes </dev/null
expect_log "already exists"
[ "$(head_branch)" = main ] || fail "the branch changed"
[ -z "$(git_in status --porcelain)" ] || fail "files changed"

# --- Answers without --yes: take the new version, delete a removed file ---
new_repo questions
install_from "$ROOT" "${ANSWERS[@]}"
echo "my change" >> "$REPO_DIR/.claude/skills/commit/SKILL.md"
echo "my change" >> "$REPO_DIR/.claude/skills/dev/SKILL.md"
echo "my change" >> "$REPO_DIR/.claude/rules/profiles.md"
git_in add -A && git_in commit -qm "project changes"
# Questions in path order: rules/profiles.md – delete, skills/commit – take,
# skills/dev – keep (empty answer); then the new key.
answers d t "" "my-value"
update_from "$NEW" ok < "$TMP/answers.txt"
expect_same .claude/skills/commit/SKILL.md "$T/.claude/skills/commit/SKILL.md"
grep -q "my change" "$REPO_DIR/.claude/skills/dev/SKILL.md" || fail "the empty answer did not keep the file"
expect_missing .claude/rules/profiles.md
grep -qxF "NEW_KEY='my-value'" "$REPO_DIR/.claude/workflow.conf" || fail "the answer for the new key is lost"

# --- No manifest: refused ---
new_repo no-manifest
mkdir -p "$REPO_DIR/.claude"
echo "PROFILE=project" > "$REPO_DIR/.claude/workflow.conf"
update_from "$ROOT" fail </dev/null
expect_log "without the install manifest"
expect_file .claude/workflow.conf "PROFILE=project"
expect_missing CLAUDE.md

# --- own-oss: one commit on the current branch, no task branch ---
new_repo own-oss
# Profile, name, remote, code repository, language, hide commits, commit, branches,
# merge, confirmation.
install_from "$ROOT" own-oss demo "" "" one n y trunk local y
BEFORE=$(git_in rev-parse HEAD)
update_from "$NEW" ok --yes </dev/null
[ "$(head_branch)" = main ] || fail "own-oss got a task branch"
[ "$(git_in rev-list --count "$BEFORE"..HEAD)" = 1 ] || fail "own-oss update is not one commit"
grep -qx 'code/' "$REPO_DIR/.gitignore" || fail "code/ left .gitignore"

# --- Hidden workflow files: no branch, no commit ---
new_repo hidden
git_in commit -q --allow-empty -m init
# Hide files: yes.
install_from "$ROOT" project demo "" one y n n trunk local y
git_in add -A && git_in commit -qm "gitignore"
update_from "$NEW" ok --yes </dev/null
[ "$(head_branch)" = main ] || fail "hidden: a branch was created"
[ "$(git_in rev-list --count HEAD)" = 2 ] || fail "hidden: a commit was created"
expect_file .claude/rules/new-rule.md "new rule"
expect_log "nothing is committed"

# --- workflow.sh update runs install.sh of WT_SOURCE ---
new_repo workflow-sh
install_from "$ROOT" "${ANSWERS[@]}"
run_in_repo ok env WT_SOURCE="$NEW" bash .claude/scripts/workflow.sh update --yes </dev/null
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "workflow.sh update did not update"

# --- uninstall.sh with the manifest, answer from stdin ---
new_repo uninstall
# Hide commits: yes – .claude/settings.json of the installer holds attribution too.
install_from "$ROOT" project demo "" one n y y trunk local y
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO_DIR/.claude/workflow-template/manifest" \
    || fail "the manifest misses the installer file"
echo "project rule" > "$REPO_DIR/.claude/rules/project-workflow.md"
echo '{}' > "$REPO_DIR/.claude/settings.local.json"
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_missing CLAUDE.md
expect_missing WORKFLOW.md
expect_missing .context
expect_missing .claude/workflow.conf
expect_missing .claude/workflow-template
expect_missing .claude/skills
expect_missing .claude/scripts
expect_missing .claude/settings.json
expect_missing .claude/rules/artifacts.md
expect_file .claude/rules/project-workflow.md "project rule"
expect_file .claude/settings.local.json "{}"
expect_log ".claude/rules/project-workflow.md"
grep -q 'workflow-template' "$REPO_DIR/.gitignore" && fail "the .gitignore block is left"

# --- uninstall.sh keeps ADRs and the product file inside .context/ ---
new_repo uninstall-context
run_in_repo ok env WT_SOURCE="$ROOT" WT_DECISIONS_DIR=.context/decisions \
    WT_PRODUCT_FILE=.context/product.md bash "$INSTALLER" --yes </dev/null
echo "own ADR" > "$REPO_DIR/.context/decisions/2026-01-01-own.md"
echo "task" > "$REPO_DIR/.context/tasks/one.md"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO_DIR/.claude/workflow-template/manifest" \
    || fail "the manifest misses the installer settings.json"
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
[ -f "$REPO_DIR/.context/decisions/README.md" ] || fail "the ADR index is removed"
expect_file .context/decisions/2026-01-01-own.md "own ADR"
[ -f "$REPO_DIR/.context/product.md" ] || fail "the product file is removed"
expect_missing .context/tasks
expect_missing .context/blueprint.md
expect_missing CLAUDE.md
expect_missing .claude/workflow.conf
# Without hiding the commits the installer writes .claude/settings.json too.
expect_missing .claude/settings.json
expect_log ".context/ except the project documents"
# A second run without workflow.conf keeps them too.
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_file .context/decisions/2026-01-01-own.md "own ADR"
[ -f "$REPO_DIR/.context/product.md" ] || fail "the product file is removed by the second run"

# --- .claude/settings.json: the handoff hook and the threshold ---
# expect_settings <message> <python>: as in install-agent.sh, python asserts about
# "data" – .claude/settings.json – and "root" – the file of this repository; "hook" is
# the handoff entry of "root".
expect_settings() {
    python3 -c 'import json, sys
data = json.load(open(sys.argv[2]))
root = json.load(open(sys.argv[3]))
hook = root["hooks"]["SessionStart"][0]
exec(sys.argv[1])' "$2" "$REPO_DIR/.claude/settings.json" "$ROOT/.claude/settings.json" \
        || fail "settings.json: $1"
}
WINDOW_LINE="installer-key autoCompactWindow .claude/settings.json"
# forget_settings: the manifest of a project installed before the settings hook.
forget_settings() {
    sed -i.bak '/^installer/d' "$REPO_DIR/.claude/workflow-template/manifest"
    rm -f "$REPO_DIR/.claude/workflow-template/manifest.bak"
}

# from_base <name>: a copy of one installed repository – an installation per case
# would cost a second each.
SETTINGS_BASE="$TMP/settings-base"
from_base() {
    CASE="$1"
    REPO_DIR="$TMP/$1"
    cp -a "$SETTINGS_BASE" "$REPO_DIR"
}

# The new installation records the threshold it added.
new_repo settings-base
install_from "$ROOT" "${ANSWERS[@]}"
from_base settings-update
M="$REPO_DIR/.claude/workflow-template/manifest"
grep -qxF "$WINDOW_LINE" "$M" || fail "the installation does not record the threshold"
# An older project: its own settings.json without the hook, nothing else to update.
forget_settings
echo '{"model": "opus"}' > "$REPO_DIR/.claude/settings.json"
git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "the settings update made no branch"
[ "$(git_in rev-list --count main.."$UPDATE_BRANCH")" = 1 ] || fail "the settings update is not one commit"
[ -z "$(git_in status --porcelain)" ] || fail "the settings update left uncommitted changes"
expect_settings "update adds the hook" '
assert data["model"] == "opus", data
assert data["autoCompactWindow"] == 400000, data
assert data["hooks"]["SessionStart"] == [hook], data'
expect_log ".claude/settings.json: added the SessionStart handoff hook"
expect_log "autoCompactWindow"
grep -qxF "$WINDOW_LINE" "$M" || fail "the update does not record the threshold"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$M" && fail "the project settings.json went into the manifest"
# Everything is there: nothing to update, no branch.
CASE=settings-update-again
git_in checkout -q main && git_in merge -q --ff-only "$UPDATE_BRANCH" && git_in branch -q -D "$UPDATE_BRANCH"
update_from "$ROOT" ok --yes </dev/null
expect_log "Nothing to update"
[ "$(head_branch)" = main ] || fail "a branch was created"

# The project's own threshold stays and is not recorded.
from_base settings-own-window
forget_settings
echo '{"autoCompactWindow": 200000}' > "$REPO_DIR/.claude/settings.json"
git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
expect_settings "own threshold" '
assert data["autoCompactWindow"] == 200000, data
assert data["hooks"]["SessionStart"] == [hook], data'
grep -qxF "$WINDOW_LINE" "$REPO_DIR/.claude/workflow-template/manifest" && fail "the project threshold is recorded"
# uninstall.sh: the hook goes, the threshold of the project stays.
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_settings "uninstall keeps the project threshold" 'assert data == {"autoCompactWindow": 200000}, data'

# A settings.json that git ignores: the hook alone gives no commit and no branch.
from_base settings-ignored
forget_settings
echo '{"autoCompactWindow": 200000}' > "$REPO_DIR/.claude/settings.json"
echo ".claude/settings.json" >> "$REPO_DIR/.gitignore"
git_in rm -q --cached .claude/settings.json && git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
expect_log "Nothing to update"
expect_log ".claude/settings.json: added the SessionStart handoff hook"
expect_settings "ignored file gets the hook" '
assert data["autoCompactWindow"] == 200000, data
assert data["hooks"]["SessionStart"] == [hook], data'
[ "$(head_branch)" = main ] || fail "a branch was created"

# No settings.json: the update creates it and owns it; uninstall.sh deletes it.
from_base settings-missing
forget_settings
git_in rm -q .claude/settings.json && git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
expect_same .claude/settings.json "$ROOT/.claude/settings.json"
M="$REPO_DIR/.claude/workflow-template/manifest"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$M" || fail "the created settings.json is not in the manifest"
grep -qxF "$WINDOW_LINE" "$M" || fail "the update does not record the threshold"
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_missing .claude/settings.json

# Not JSON: nothing to update, the file stays, the summary asks for the hook by hand.
from_base settings-broken
forget_settings
echo '{ broken' > "$REPO_DIR/.claude/settings.json"
git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
expect_log "Nothing to update"
expect_log "Add the hook and the compaction threshold by hand"
expect_file .claude/settings.json '{ broken'
[ "$(head_branch)" = main ] || fail "a branch was created"
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_file .claude/settings.json '{ broken'
expect_log "Remove the SessionStart hook"

# A symlink: the update and uninstall.sh leave it.
from_base settings-link
forget_settings
echo '{"model": "opus"}' > "$REPO_DIR/linked.json"
ln -sf ../linked.json "$REPO_DIR/.claude/settings.json"
git_in add -A && git_in commit -qm "older project"
update_from "$ROOT" ok --yes </dev/null
expect_log "Add the hook and the compaction threshold by hand"
[ -L "$REPO_DIR/.claude/settings.json" ] || fail "the symlink is replaced"
expect_file linked.json '{"model": "opus"}'
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_file linked.json '{"model": "opus"}'

# uninstall.sh: the installer's file with project keys loses only the hook and the
# threshold; an edited threshold stays.
from_base settings-uninstall
python3 - "$REPO_DIR/.claude/settings.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
data["model"] = "opus"
data["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": "true"}]}]
data["hooks"]["SessionStart"].append({"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]})
json.dump(data, open(sys.argv[1], "w"))
PY
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_settings "uninstall keeps the project keys" '
assert data == {"model": "opus", "hooks": {
    "Stop": [{"hooks": [{"type": "command", "command": "true"}]}],
    "SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]}],
}}, data'
expect_log "the handoff hook and the threshold of the installer"

from_base settings-uninstall-window
python3 - "$REPO_DIR/.claude/settings.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
data["autoCompactWindow"] = 300000
json.dump(data, open(sys.argv[1], "w"))
PY
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_settings "uninstall keeps an edited threshold" 'assert data == {"autoCompactWindow": 300000}, data'

# A project installed before this record: the hook goes, the threshold stays.
from_base settings-uninstall-old
forget_settings
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_settings "uninstall of an older project" 'assert data == {"autoCompactWindow": 400000}, data'

# The installer's file left with nothing of the project: deleted.
from_base settings-uninstall-empty
echo '{"autoCompactWindow": 400000}' > "$REPO_DIR/.claude/settings.json"
answers y
run_in_repo ok bash "$UNINSTALLER" < "$TMP/answers.txt"
expect_missing .claude/settings.json

# --- An update started on a task branch: the base is the integration branch ---
new_repo update-task
install_from "$ROOT" "${ANSWERS[@]}"
MAIN_SHA=$(git_in rev-parse main)
git_in checkout -q -b feature/task
echo "task" > "$REPO_DIR/task.txt"
git_in add -A && git_in commit -qm "task"
TASK_SHA=$(git_in rev-parse HEAD)
update_from "$NEW" ok --yes </dev/null
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "not on $UPDATE_BRANCH"
[ "$(git_in rev-parse HEAD^)" = "$MAIN_SHA" ] || fail "the update branch does not start from main"
[ "$(git_in rev-parse feature/task)" = "$TASK_SHA" ] || fail "the task branch changed"
expect_missing task.txt
expect_log "from main"
expect_log "feature/task is not changed"

# The update branch exists: refused, back on the task branch.
CASE=update-task-branch-taken
git_in checkout -q feature/task
update_from "$NEW" fail --yes </dev/null
expect_log "already exists"
[ "$(head_branch)" = feature/task ] || fail "not back on the task branch"
[ -z "$(git_in status --porcelain)" ] || fail "files changed"

# --- MERGE_MODE=pr with origin: the base is origin/main after fetch ---
new_repo update-origin
install_from "$ROOT" project demo "" one n n y trunk pr y
git init -q --bare "$TMP/origin.git"
git_in remote add origin "$TMP/origin.git"
git_in push -q origin main
git clone -q "$TMP/origin.git" "$TMP/other"
echo "remote" > "$TMP/other/remote.txt"
git -C "$TMP/other" add -A && git -C "$TMP/other" commit -qm "remote"
git -C "$TMP/other" push -q origin main
update_from "$NEW" ok --yes </dev/null
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "not on $UPDATE_BRANCH"
[ "$(git_in rev-parse HEAD^)" = "$(git -C "$TMP/other" rev-parse HEAD)" ] || fail "the base is not origin/main"
expect_log "from origin/main"

# --- BRANCH_MODEL=dev: the base is dev ---
new_repo update-dev
install_from "$ROOT" project demo "" one n n y dev local y
[ "$(head_branch)" = dev ] || fail "no dev branch"
echo "dev" > "$REPO_DIR/dev.txt"
git_in add -A && git_in commit -qm "dev work"
DEV_SHA=$(git_in rev-parse HEAD)
git_in checkout -q -b feature/task
echo "task" > "$REPO_DIR/task.txt"
git_in add -A && git_in commit -qm "task"
update_from "$NEW" ok --yes </dev/null
[ "$(git_in rev-parse HEAD^)" = "$DEV_SHA" ] || fail "the update branch does not start from dev"
expect_log "from dev"

# --- An ignored file of the task branch that the base tracks: refused, kept ---
new_repo update-ignored-clash
install_from "$ROOT" "${ANSWERS[@]}"
echo "shared" > "$REPO_DIR/local.env"
git_in add -A && git_in commit -qm "tracked local.env"
git_in checkout -q -b feature/task
git_in rm -q --cached local.env
echo "local.env" > "$REPO_DIR/.git/info/exclude"
echo "mine" > "$REPO_DIR/local.env"
git_in commit -qm "untrack local.env"
update_from "$NEW" fail --yes </dev/null
expect_log "local.env"
[ "$(head_branch)" = feature/task ] || fail "not on the task branch"
expect_file local.env "mine"

[ "$FAILED" -eq 0 ] || exit 1
echo "OK: install-update"
