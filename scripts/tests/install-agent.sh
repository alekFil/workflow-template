#!/bin/bash
# Checks the installation by an agent: install.sh --yes with the WT_* variables, a
# directory without git, an existing project, and --take-over of an older workflow.
# Usage: bash scripts/tests/install-agent.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="$ROOT/scripts/install.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-install-agent-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
# The cases without git must not see a repository around $TMP.
export GIT_CEILING_DIRECTORIES="$TMP"
# The test sets every WT_* variable it needs itself.
unset WT_PROFILE WT_NAME WT_REMOTE WT_CODE_REPO WT_UPSTREAM_REPO WT_UPSTREAM_BRANCH \
    WT_COMM_LANG WT_CONTEXT_LANG WT_CODE_LANG WT_HIDE_FILES WT_HIDE_COMMITS WT_COMMIT \
    WT_BRANCH_MODEL WT_MERGE_MODE WT_REF WT_DECISIONS_DIR WT_PRODUCT_FILE
TODAY=$(date +%Y-%m-%d)
UPDATE_BRANCH="feature/workflow-update-$TODAY"

FAILED=0
fail() { echo "FAIL: $CASE: $1" >&2; FAILED=1; }

# new_dir <case>: an empty directory without git.
new_dir() {
    CASE="$1"
    REPO_DIR="$TMP/$1"
    mkdir -p "$REPO_DIR"
}
new_repo() {
    new_dir "$1"
    git init -q -b main "$REPO_DIR"
}

# run <ok|fail> <command>...: in the project directory, without a terminal (setsid),
# stdin from the caller. Output – $LOG.
run() {
    local expect="$1" rc=0
    shift
    LOG="$TMP/$CASE.$RANDOM.log"
    (
        cd "$REPO_DIR" || exit 1
        cat | perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' "$@"
    ) > "$LOG" 2>&1 || rc=$?
    if [ "$expect" = ok ] && [ "$rc" -ne 0 ]; then
        cat "$LOG" >&2; fail "command failed: $*"
    elif [ "$expect" = fail ] && [ "$rc" -eq 0 ]; then
        cat "$LOG" >&2; fail "command should fail: $*"
    fi
    return 0
}
# installer <ok|fail> [VAR=value]... [-- args]: install.sh of this repository, no input.
installer() {
    local expect="$1" envs=()
    shift
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do envs+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    run "$expect" env WT_SOURCE="$ROOT" "${envs[@]}" bash "$INSTALLER" "$@" </dev/null
}

expect_log() { grep -qF -- "$1" "$LOG" || { cat "$LOG" >&2; fail "output misses: $1"; }; }
expect_file() { [ "$(cat "$REPO_DIR/$1" 2>/dev/null)" = "$2" ] || fail "$1: unexpected content"; }
expect_missing() { [ ! -e "$REPO_DIR/$1" ] || fail "$1 should not exist"; }
expect_same() { cmp -s "$REPO_DIR/$1" "$2" || fail "$1 differs from $2"; }
expect_conf() { grep -qx "$1" "$REPO_DIR/.claude/workflow.conf" || fail "workflow.conf misses $1"; }
# expect_settings <message> <python>: python asserts about "data" – .claude/settings.json
# of the project – and "root" – the same file of this repository.
expect_settings() {
    python3 -c 'import json, sys
data, root = (json.load(open(path)) for path in sys.argv[2:4])
exec(sys.argv[1])' "$2" "$REPO_DIR/.claude/settings.json" "$ROOT/.claude/settings.json" \
        || fail "settings.json: $1"
}
git_in() { git -C "$REPO_DIR" "$@"; }
head_branch() { git_in branch --show-current; }
# A listing of the directory, to prove that a refused run changed nothing.
snapshot() { (cd "$REPO_DIR" && find . -path ./.git/index -prune -o -print | LC_ALL=C sort && git status --porcelain 2>/dev/null; git branch 2>/dev/null) | cksum; }

# --- --yes in a directory without git: the command of INSTALL.md ---
new_dir yes-no-git
CASE=yes-no-git
LOG="$TMP/$CASE.log"
(
    cd "$REPO_DIR"
    perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' bash -c \
        'WT_SOURCE="$1" WT_NAME=demo WT_COMM_LANG=Russian WT_BRANCH_MODEL=dev WT_MERGE_MODE=pr WT_COMMIT=y bash -s -- --yes < "$2"' \
        _ "$ROOT" "$INSTALLER"
) > "$LOG" 2>&1 || { cat "$LOG" >&2; fail "installer failed"; }
[ -d "$REPO_DIR/.git" ] || fail "no git init"
expect_conf BRANCH_MODEL=dev
expect_conf MERGE_MODE=pr
grep -qx -- '- Communication: Russian' "$REPO_DIR/CLAUDE.md" || fail "the language is not filled"
grep -q '^# demo ' "$REPO_DIR/CLAUDE.md" || fail "the name is not filled"
[ -z "$(git_in status --porcelain)" ] || fail "WT_COMMIT=y did not commit everything"
git_in show-ref --verify --quiet refs/heads/dev || fail "no dev branch"
git_in show-ref --verify --quiet refs/heads/main || fail "git init did not create main"
[ -f "$REPO_DIR/.claude/workflow-template/manifest" ] || fail "no manifest"
expect_log "Fill in the placeholders of CLAUDE.md and"
expect_log ".context/blueprint.md"

# --- --yes with the defaults ---
new_dir defaults
installer ok -- --yes
expect_conf PROFILE=project
expect_conf BRANCH_MODEL=trunk
expect_conf MERGE_MODE=local
grep -q '^# defaults ' "$REPO_DIR/CLAUDE.md" || fail "the name is not the directory name"
grep -qx -- '- Communication: English' "$REPO_DIR/CLAUDE.md" || fail "the language is not English"
[ -z "$(git_in rev-list --all 2>/dev/null)" ] || fail "a commit without WT_COMMIT"
# A new .claude/settings.json: the handoff hook and the threshold, as in this repository.
expect_same .claude/settings.json "$ROOT/.claude/settings.json"
grep -q '^installer [0-9a-f]* .claude/settings.json$' "$REPO_DIR/.claude/workflow-template/manifest" \
    || fail "the manifest misses the installer settings.json"
grep -qx 'installer-key autoCompactWindow .claude/settings.json' "$REPO_DIR/.claude/workflow-template/manifest" \
    || fail "the manifest misses the threshold of the installer"
# The settings script reports what it added; the installer keeps it out of its output.
grep -qxE 'hook|autoCompactWindow' "$LOG" && fail "the output holds the lines of the settings script"

# --- Hide commits: the new settings.json holds attribution too ---
new_dir hide-commits
installer ok WT_HIDE_COMMITS=y -- --yes
expect_settings "attribution or hook" '
assert data.pop("attribution") == {"commit": "", "pr": ""}
assert data == root'

# --- A wrong value: an error with the variable, nothing changed ---
new_dir wrong-value
echo "mine" > "$REPO_DIR/file.txt"
installer fail WT_MERGE_MODE=squash -- --yes
expect_log "WT_MERGE_MODE"
[ "$(ls -A "$REPO_DIR")" = "file.txt" ] || fail "the directory changed"

new_repo wrong-yes-no
BEFORE=$(snapshot)
installer fail WT_COMMIT=yes -- --yes
expect_log "WT_COMMIT"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

new_dir contribution-no-upstream
installer fail WT_PROFILE=contribution -- --yes
expect_log "WT_UPSTREAM_REPO"
[ -z "$(ls -A "$REPO_DIR")" ] || fail "the directory changed"

new_repo contribution
installer ok WT_PROFILE=contribution WT_UPSTREAM_REPO=https://example.com/lib.git WT_BRANCH_MODEL=dev -- --yes
expect_conf PROFILE=contribution
expect_conf BRANCH_MODEL=trunk
expect_conf MERGE_MODE=pr
expect_conf UPSTREAM_REPO=https://example.com/lib.git
expect_conf UPSTREAM_BRANCH=main

# --- Arguments ---
new_repo arguments
installer fail -- --force
expect_log "unknown argument"
installer fail -- --yes old.md
expect_log "only with --take-over"
installer fail -- --take-over --yes
expect_log "no older workflow"
[ -z "$(ls -A "$REPO_DIR" | grep -v '^.git$')" ] || fail "the directory changed"

# --- Scenario 2: an existing project with its own CLAUDE.md, skills, settings ---
new_repo existing
mkdir -p "$REPO_DIR/.claude/skills/my-skill"
echo "my claude" > "$REPO_DIR/CLAUDE.md"
echo "my skill" > "$REPO_DIR/.claude/skills/my-skill/SKILL.md"
echo '{"model": "opus"}' > "$REPO_DIR/.claude/settings.json"
echo "code" > "$REPO_DIR/main.py"
git_in add -A && git_in commit -qm "project"
installer ok WT_NAME=demo WT_HIDE_COMMITS=y WT_COMMIT=y -- --yes
expect_file CLAUDE.md "my claude"
expect_file .claude/skills/my-skill/SKILL.md "my skill"
expect_settings "the merge" 'assert data == {"model": "opus", **root}, data'
expect_file main.py "code"
grep -q '^# demo ' "$REPO_DIR/.claude/workflow-template/CLAUDE.md.installed" || fail "no filled CLAUDE.md copy"
grep -q '^installer ' "$REPO_DIR/.claude/workflow-template/manifest" && fail "the project settings.json is in the manifest"
expect_log "CLAUDE.md is kept"
expect_log ".claude/settings.json is kept"
expect_log "the installer added the SessionStart handoff hook"
grep -qx 'installer-key autoCompactWindow .claude/settings.json' "$REPO_DIR/.claude/workflow-template/manifest" \
    || fail "the manifest misses the threshold added to the project file"
expect_log '"attribution": { "commit": "", "pr": "" }'
[ -f "$REPO_DIR/.claude/skills/commit/SKILL.md" ] || fail "template skills are missing"

# --- The project settings.json with its own threshold and hooks ---
new_repo own-settings
mkdir -p "$REPO_DIR/.claude"
cat > "$REPO_DIR/.claude/settings.json" <<'JSON'
{
  "autoCompactWindow": 200000,
  "hooks": {
    "SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "echo bye"}]}]
  }
}
JSON
installer ok -- --yes
expect_settings "own keys" '
assert data["autoCompactWindow"] == 200000
assert data["hooks"]["Stop"] == [{"hooks": [{"type": "command", "command": "echo bye"}]}]
assert data["hooks"]["SessionStart"][0]["matcher"] == "startup"
assert data["hooks"]["SessionStart"][1:] == root["hooks"]["SessionStart"], data'
expect_missing .claude/settings.json.tmp
grep -q '^installer' "$REPO_DIR/.claude/workflow-template/manifest" && fail "the project settings.json is in the manifest"

# --- The project settings.json that is not JSON stays as is ---
new_repo bad-settings
mkdir -p "$REPO_DIR/.claude"
echo '{ broken' > "$REPO_DIR/.claude/settings.json"
installer ok -- --yes
expect_file .claude/settings.json '{ broken'
expect_missing .claude/settings.json.tmp
expect_log "Add the hook and the compaction threshold by hand"

# --- Scenario 3: the older workflow ---
# old_workflow: a current installation without the manifest, with changes of the
# project and old files.
old_workflow() {
    new_repo "$1"
    installer ok WT_NAME=old -- --yes
    rm -rf "$REPO_DIR/.claude/workflow-template"
    echo "old version" >> "$REPO_DIR/.claude/skills/commit/SKILL.md"
    mkdir -p "$REPO_DIR/.claude/commands" "$REPO_DIR/.claude/skills/meta" "$REPO_DIR/.claude/skills/own"
    echo "old command" > "$REPO_DIR/.claude/commands/go.md"
    echo "old meta" > "$REPO_DIR/.claude/skills/meta/cc-commit.md"
    echo "own skill" > "$REPO_DIR/.claude/skills/own/SKILL.md"
    echo "old to-do" > "$REPO_DIR/.context/to-do.md"
    echo "old claude" > "$REPO_DIR/CLAUDE.md"
    sed -i.bak -e '/^LEAD=/d' -e 's/^BRANCH_MODEL=.*/BRANCH_MODEL=dev/' "$REPO_DIR/.claude/workflow.conf"
    rm -f "$REPO_DIR/.claude/workflow.conf.bak"
    git_in add -A && git_in commit -qm "old workflow"
}

old_workflow take-over
CASE=plain-install-refused
BEFORE=$(snapshot)
installer fail -- --yes
expect_log "without the install manifest"
expect_log "--take-over"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

CASE=take-over-bad-paths
echo "not the project" > "$TMP/outside"
installer fail -- --take-over --yes ../outside
expect_log "outside the project"
installer fail -- --take-over --yes .claude/commands missing.md
expect_log "not found"
installer fail -- --take-over --yes .claude
expect_log "workflow.conf"
installer fail -- --take-over --yes .git
expect_log "inside .git"
installer fail -- --take-over --yes .
expect_log "outside the project"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"
[ -f "$REPO_DIR/.claude/commands/go.md" ] || fail "an old file was deleted"
[ -f "$TMP/outside" ] || fail "a file outside the project was deleted"

CASE=take-over
installer ok WT_NAME=demo WT_MERGE_MODE=pr -- --take-over --yes .claude/commands/ .claude/skills/meta
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "not on $UPDATE_BRANCH"
[ "$(git_in rev-list --count main..HEAD)" = 1 ] || fail "not one commit"
[ -z "$(git_in status --porcelain)" ] || fail "uncommitted changes"
expect_same .claude/skills/commit/SKILL.md "$ROOT/template/.claude/skills/commit/SKILL.md"
expect_missing .claude/commands
expect_missing .claude/skills/meta
expect_file .claude/skills/own/SKILL.md "own skill"
expect_file .context/to-do.md "old to-do"
expect_file CLAUDE.md "old claude"
expect_conf BRANCH_MODEL=dev
expect_conf LEAD=manual
[ "$(grep -c '^LEAD=' "$REPO_DIR/.claude/workflow.conf")" = 1 ] || fail "LEAD is not added once"
M="$REPO_DIR/.claude/workflow-template/manifest"
grep -qx 'answer PROJECT_NAME demo' "$M" || fail "the manifest misses WT_NAME"
grep -q '^file [0-9a-f]* .claude/skills/commit/SKILL.md$' "$M" || fail "the manifest misses a template file"
grep -q ' .claude/skills/own/SKILL.md$' "$M" && fail "the own skill is in the manifest"
grep -q '^# demo ' "$REPO_DIR/.claude/workflow-template/CLAUDE.md.installed" || fail "no filled CLAUDE.md copy"
expect_log ".claude/skills/commit/SKILL.md"
expect_log "CLAUDE.md is kept"

CASE=take-over-then-update
installer ok -- --yes
expect_log "Nothing to update"

CASE=take-over-with-manifest
BEFORE=$(snapshot)
installer fail -- --take-over --yes
expect_log "has the install manifest"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

# --- Take-over of v1: no workflow.conf ---
new_repo v1
mkdir -p "$REPO_DIR/.claude/skills/meta" "$REPO_DIR/.context"
echo "index" > "$REPO_DIR/.claude/index.md"
echo "meta" > "$REPO_DIR/.claude/skills/meta/cc-commit.md"
echo "v1 claude" > "$REPO_DIR/CLAUDE.md"
echo "v1 blueprint" > "$REPO_DIR/.context/blueprint.md"
git_in add -A && git_in commit -qm "v1"
installer ok WT_BRANCH_MODEL=dev WT_MERGE_MODE=pr -- --take-over --yes .claude/index.md .claude/skills/meta
head -1 "$REPO_DIR/.claude/workflow.conf" | grep -q '^# Workflow settings' || fail "workflow.conf has no header"
expect_conf PROFILE=project
expect_conf BRANCH_MODEL=dev
expect_conf MERGE_MODE=pr
expect_conf LEAD=manual
expect_missing .claude/index.md
expect_file .context/blueprint.md "v1 blueprint"
[ -f "$REPO_DIR/.context/tasks/.gitkeep" ] || fail "missing .context/ files are not added"
[ -f "$REPO_DIR/docs/product.md" ] || fail "missing docs/ files are not added"
bash -n "$REPO_DIR/.claude/workflow.conf" || fail "workflow.conf is not valid shell"

# --- Take-over without --yes: answers from stdin ---
old_workflow take-over-questions
CASE=take-over-questions
# Name, three languages (default), then the new key LEAD.
printf '%s\n' named "" "" "" auto > "$TMP/answers.txt"
run ok env WT_SOURCE="$ROOT" bash "$INSTALLER" --take-over < "$TMP/answers.txt"
grep -qx 'answer PROJECT_NAME named' "$REPO_DIR/.claude/workflow-template/manifest" || fail "the typed name is lost"
expect_conf "LEAD='auto'"
expect_file .claude/commands/go.md "old command"

# --- Take-over of v1 without --yes: the profile and the branches come first ---
new_repo v1-questions
mkdir -p "$REPO_DIR/.claude/skills/meta"
echo "meta" > "$REPO_DIR/.claude/skills/meta/cc-commit.md"
git_in add -A && git_in commit -qm "v1"
# Profile, branch model (default), merge mode, code repository (none), name, three
# languages (default); the other new keys take the defaults at the end of input.
printf '%s\n' own-oss "" pr "" v1q "" "" "" > "$TMP/answers.txt"
run ok env WT_SOURCE="$ROOT" bash "$INSTALLER" --take-over < "$TMP/answers.txt"
grep -qx 'answer PROFILE own-oss' "$REPO_DIR/.claude/workflow-template/manifest" || fail "the manifest misses the typed profile"
expect_conf PROFILE=own-oss
expect_conf CODE_DIR=code
expect_conf DECISIONS_DIR=code/docs/decisions
expect_conf MERGE_MODE=pr
expect_conf BRANCH_MODEL=trunk
grep -qx 'code/' "$REPO_DIR/.gitignore" || fail "code/ is not in .gitignore"
[ "$(head_branch)" = main ] || fail "own-oss got a task branch"

# --- --yes in a subdirectory of a repository: no nested repository ---
new_repo parent
mkdir "$REPO_DIR/sub"
REPO_DIR="$REPO_DIR/sub"
installer fail -- --yes
expect_missing .git
[ -z "$(ls -A "$REPO_DIR")" ] || fail "the subdirectory changed"

# --- Take-over of a hidden workflow: no commit, a copy of the deleted paths ---
new_repo hidden
git_in commit -q --allow-empty -m init
installer ok WT_HIDE_FILES=y -- --yes
rm -rf "$REPO_DIR/.claude/workflow-template"
mkdir -p "$REPO_DIR/.claude/commands"
echo "old command" > "$REPO_DIR/.claude/commands/go.md"
git_in add -A && git_in commit -qm "gitignore"
installer ok -- --take-over --yes .claude/commands
[ "$(head_branch)" = main ] || fail "a branch was created"
[ "$(git_in rev-list --count HEAD)" = 2 ] || fail "a commit was created"
expect_missing .claude/commands
expect_file .claude/workflow-template/taken-over/.claude/commands/go.md "old command"
expect_log "nothing is committed"

# --- Kept from the acceptance of agent-install ---
# A skill with the name of a template skill means an older workflow, even without
# workflow.conf: a plain installation would replace it without asking.
new_repo template-named-skill
mkdir -p "$REPO_DIR/.claude/skills/close"
echo "old close" > "$REPO_DIR/.claude/skills/close/SKILL.md"
git_in add -A && git_in commit -qm old
installer fail -- --yes
expect_log "--take-over"
expect_file .claude/skills/close/SKILL.md "old close"

old_workflow take-over-dirty
echo "uncommitted" >> "$REPO_DIR/CLAUDE.md"
installer fail -- --take-over --yes .claude/commands
[ -f "$REPO_DIR/.claude/commands/go.md" ] || fail "an old file was deleted on a dirty tree"
[ "$(head_branch)" = main ] || fail "a branch was created on a dirty tree"

old_workflow take-over-own-key
echo "MY_KEY=1" >> "$REPO_DIR/.claude/workflow.conf"
git_in commit -qam "own key"
installer ok -- --take-over --yes .claude/commands .claude/skills/meta
expect_conf MY_KEY=1
[ -z "$(grep -oE '^[A-Z_]+=' "$REPO_DIR/.claude/workflow.conf" | sort | uniq -d)" ] \
    || fail "a key of workflow.conf is there twice"
M="$REPO_DIR/.claude/workflow-template/manifest"
while read -r kind hash path; do
    [ "$kind" = file ] || continue
    [ "$(git_in hash-object "$path" 2>/dev/null)" = "$hash" ] || fail "manifest hash of $path"
done < "$M"
# An update from a changed template after the take-over: the changed template skill
# is replaced without a question, the own skill stays.
CASE=take-over-then-changed-template
NEW="$TMP/new-template"
mkdir -p "$NEW" && cp -a "$ROOT/template" "$ROOT/scripts" "$NEW/"
echo "New template line." >> "$NEW/template/.claude/skills/close/SKILL.md"
git_in checkout -q main && git_in merge -q --ff-only "$UPDATE_BRANCH" && git_in branch -q -D "$UPDATE_BRANCH"
installer ok WT_SOURCE="$NEW" -- --yes
grep -q "New template line." "$REPO_DIR/.claude/skills/close/SKILL.md" || fail "the changed skill is not replaced"
expect_file .claude/skills/own/SKILL.md "own skill"

# --- The place of ADRs and the product file ---
new_repo docs-paths
echo "code" > "$REPO_DIR/main.py"
git_in add -A && git_in commit -qm "project"
installer ok WT_DECISIONS_DIR=adr/ WT_PRODUCT_FILE=PRODUCT.md -- --yes
expect_conf DECISIONS_DIR=adr
expect_conf PRODUCT_FILE=PRODUCT.md
[ -f "$REPO_DIR/adr/README.md" ] || fail "no ADR index in adr/"
[ -f "$REPO_DIR/PRODUCT.md" ] || fail "no product file"
expect_missing docs

# .context/ holds them too.
new_repo docs-paths-context
echo "code" > "$REPO_DIR/main.py"
git_in add -A && git_in commit -qm "project"
installer ok WT_DECISIONS_DIR=.context/decisions WT_PRODUCT_FILE=.context/product.md -- --yes
expect_conf DECISIONS_DIR=.context/decisions
expect_conf PRODUCT_FILE=.context/product.md
[ -f "$REPO_DIR/.context/decisions/README.md" ] || fail "no ADR index in .context/decisions/"
[ -f "$REPO_DIR/.context/product.md" ] || fail "no product file"
expect_missing docs

new_repo docs-bad-paths
ln -s "$TMP" "$REPO_DIR/outside-link"
echo "readme" > "$REPO_DIR/README.md"
mkdir "$REPO_DIR/somedir"
BEFORE=$(snapshot)
for bad in /abs/adr ../adr a/../adr ./adr "a//b" .git/adr .claude/adr CLAUDE.md "my adr" \
    outside-link/adr README.md README.md/adr -rf adr/-x \
    .context .context/tasks/adr .context/notes .context/history/adr .context/discussions \
    .context/blueprint.md .context/status.md; do
    installer fail WT_DECISIONS_DIR="$bad" -- --yes
    expect_log "WT_DECISIONS_DIR"
done
for bad in /tmp/product.md somedir -rf; do
    installer fail WT_PRODUCT_FILE="$bad" -- --yes
    expect_log "WT_PRODUCT_FILE"
done
installer fail WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=adr/product.md -- --yes
expect_log "WT_PRODUCT_FILE"
installer fail WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=adr -- --yes
expect_log "WT_PRODUCT_FILE"
installer fail WT_DECISIONS_DIR=product/adr WT_PRODUCT_FILE=product -- --yes
expect_log "WT_DECISIONS_DIR"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

# A documentation site: with --yes the installer stops until both places are set.
new_repo docs-site
mkdir -p "$REPO_DIR/docs"
echo "site" > "$REPO_DIR/zensical.toml"
echo "# Home" > "$REPO_DIR/docs/index.md"
git_in add -A && git_in commit -qm "site"
BEFORE=$(snapshot)
installer fail -- --yes
expect_log "zensical.toml"
expect_log "WT_DECISIONS_DIR"
expect_log "WT_PRODUCT_FILE"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"
installer ok WT_DECISIONS_DIR=project/adr WT_PRODUCT_FILE=project/product.md -- --yes
[ "$(ls "$REPO_DIR/docs")" = "index.md" ] || fail "the template went into the site docs/"
[ -f "$REPO_DIR/project/adr/README.md" ] || fail "no ADR index"

# Without --yes the installer asks for the places.
new_repo docs-site-questions
echo "site" > "$REPO_DIR/mkdocs.yml"
# Overwrite, profile, name, remote, language, hide files, hide commits, commit,
# branches, merge, folder of ADRs, product file (default), confirmation.
printf '%s\n' y project demo "" one n n n trunk local adr "" y > "$TMP/answers.txt"
run ok env WT_SOURCE="$ROOT" bash "$INSTALLER" < "$TMP/answers.txt"
expect_log "mkdocs.yml"
expect_conf DECISIONS_DIR=adr
expect_conf PRODUCT_FILE=docs/product.md
[ -f "$REPO_DIR/adr/README.md" ] || fail "no ADR index in adr/"

# --- Take-over on a task branch of a project with a site: the base is main ---
# old_site_workflow <case>: the older workflow without the places of ADRs and the
# product file, a site, a committed status.md.
old_site_workflow() {
    old_workflow "$1"
    sed -i.bak -e '/^DECISIONS_DIR=/d' -e '/^PRODUCT_FILE=/d' "$REPO_DIR/.claude/workflow.conf"
    rm -f "$REPO_DIR/.claude/workflow.conf.bak" "$REPO_DIR/docs/product.md"
    rm -rf "$REPO_DIR/docs/decisions"
    mkdir -p "$REPO_DIR/docs"
    echo "site" > "$REPO_DIR/zensical.toml"
    echo "# Home" > "$REPO_DIR/docs/index.md"
    echo "old status" > "$REPO_DIR/.context/status.md"
    git_in add -A && git_in add -f .context/status.md && git_in commit -qm "site"
}
old_site_workflow take-over-task
MAIN_SHA=$(git_in rev-parse main)
git_in checkout -q -b feature/task
echo "task" > "$REPO_DIR/task-only.txt"
git_in add -A && git_in commit -qm "task"
TASK_SHA=$(git_in rev-parse HEAD)

CASE=take-over-task-site-yes
BEFORE=$(snapshot)
installer fail -- --take-over --yes .claude/commands
expect_log "WT_DECISIONS_DIR"
[ "$(head_branch)" = feature/task ] || fail "not back on the task branch"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

CASE=take-over-task-path-on-task-branch
installer fail WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=PRODUCT.md -- --take-over --yes task-only.txt
expect_log "not found"
[ "$(head_branch)" = feature/task ] || fail "not back on the task branch"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"

CASE=take-over-task
installer ok WT_DECISIONS_DIR=adr WT_PRODUCT_FILE=PRODUCT.md -- --take-over --yes .claude/commands
[ "$(head_branch)" = "$UPDATE_BRANCH" ] || fail "not on $UPDATE_BRANCH"
[ "$(git_in rev-parse HEAD^)" = "$MAIN_SHA" ] || fail "the update branch does not start from main"
git_in merge-base --is-ancestor "$TASK_SHA" HEAD && fail "the task commit is in the update branch"
[ "$(git_in rev-parse feature/task)" = "$TASK_SHA" ] || fail "the task branch changed"
expect_conf DECISIONS_DIR=adr
expect_conf PRODUCT_FILE=PRODUCT.md
[ -f "$REPO_DIR/adr/README.md" ] || fail "no ADR index in adr/"
[ "$(ls "$REPO_DIR/docs")" = "index.md" ] || fail "the template went into the site docs/"
expect_log "from main"
expect_log "feature/task is not changed"
[ -z "$(git_in ls-files .context/status.md)" ] || fail "status.md is still in git"
expect_file .context/status.md "old status"
expect_log "Removed from git, kept on disk:"
[ -z "$(git_in status --porcelain)" ] || fail "uncommitted changes"

# ADRs and the product file in .context/ of a project with a site.
old_site_workflow take-over-site-context
installer ok WT_DECISIONS_DIR=.context/decisions WT_PRODUCT_FILE=.context/product.md -- --take-over --yes .claude/commands
expect_conf DECISIONS_DIR=.context/decisions
expect_conf PRODUCT_FILE=.context/product.md
[ -f "$REPO_DIR/.context/decisions/README.md" ] || fail "no ADR index in .context/decisions/"
[ -f "$REPO_DIR/.context/product.md" ] || fail "no product file"
[ "$(ls "$REPO_DIR/docs")" = "index.md" ] || fail "the template went into the site docs/"
[ -z "$(git_in status --porcelain)" ] || fail "uncommitted changes"

# An old path that holds the place of ADRs or lies in it would delete the project
# ADRs: refused before any change.
old_site_workflow take-over-old-path-holds-adr
mkdir -p "$REPO_DIR/.context/decisions"
echo "own ADR" > "$REPO_DIR/.context/decisions/2026-01-01-own.md"
git_in add -A && git_in commit -qm "own ADR"
BEFORE=$(snapshot)
installer fail WT_DECISIONS_DIR=.context/decisions WT_PRODUCT_FILE=PRODUCT.md -- --take-over --yes .context
expect_log ".context holds .context/decisions"
installer fail WT_DECISIONS_DIR=.context/decisions WT_PRODUCT_FILE=PRODUCT.md -- --take-over --yes .context/decisions/2026-01-01-own.md
expect_log "lies inside .context/decisions"
[ "$(snapshot)" = "$BEFORE" ] || fail "the directory changed"
[ "$(head_branch)" = main ] || fail "not back on main"

# The same take-over without --yes asks for the places.
old_site_workflow take-over-site-questions
# Folder of ADRs, product file (default), name, three languages (default); the new
# key LEAD takes the default at the end of input.
printf '%s\n' adr "" named "" "" "" > "$TMP/answers.txt"
run ok env WT_SOURCE="$ROOT" bash "$INSTALLER" --take-over < "$TMP/answers.txt"
expect_log "zensical.toml"
expect_conf DECISIONS_DIR=adr
expect_conf PRODUCT_FILE=docs/product.md
grep -qx 'answer PROJECT_NAME named' "$REPO_DIR/.claude/workflow-template/manifest" || fail "the typed name is lost"

[ "$FAILED" -eq 0 ] || exit 1
echo "OK: install-agent"
