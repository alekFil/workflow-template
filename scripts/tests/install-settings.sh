#!/bin/bash
# Checks .claude/settings.json on the update, the take-over and uninstall.sh: the
# handoff hook, the compaction threshold and the keys of the project. Kept from the
# acceptance of update-settings-hook.
# Usage: bash scripts/tests/install-settings.sh
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="$ROOT/scripts/install.sh"
UNINSTALLER="$ROOT/scripts/uninstall.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-accept-settings-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_CEILING_DIRECTORIES="$TMP"
unset WT_PROFILE WT_NAME WT_REMOTE WT_CODE_REPO WT_UPSTREAM_REPO WT_UPSTREAM_BRANCH \
    WT_COMM_LANG WT_CONTEXT_LANG WT_CODE_LANG WT_HIDE_FILES WT_HIDE_COMMITS WT_COMMIT \
    WT_BRANCH_MODEL WT_MERGE_MODE WT_REF WT_DECISIONS_DIR WT_PRODUCT_FILE

STATUS=0
WHY=""
why() { [ -n "$WHY" ] || WHY="$1"; }
# result <new|keep> <text>: OK or FAIL by $WHY, then WHY is reset.
result() {
    if [ -z "$WHY" ]; then
        echo "OK [$1] $2"
    else
        echo "FAIL [$1] $2"
        echo "    $WHY"
        STATUS=1
    fi
    WHY=""
}

# new_repo <name> [settings json]: a repository on main with one commit; the json
# becomes the project .claude/settings.json of that commit.
new_repo() {
    REPO="$TMP/$1"
    git init -q -b main "$REPO"
    echo "code" > "$REPO/main.py"
    if [ $# -gt 1 ]; then
        mkdir -p "$REPO/.claude"
        printf '%s\n' "$2" > "$REPO/.claude/settings.json"
    fi
    git -C "$REPO" add -A && git -C "$REPO" commit -qm init
}

# run <stdin file> <command>...: in $REPO, without a terminal. Exit code – RC, output – LOG.
run() {
    local input="$1"
    shift
    LOG="$TMP/log.$RANDOM$RANDOM"
    RC=0
    (
        cd "$REPO" || exit 1
        perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' "$@" < "$input"
    ) > "$LOG" 2>&1 || RC=$?
}
NO_INPUT="$TMP/no-input"
: > "$NO_INPUT"
YES_INPUT="$TMP/yes-input"
echo y > "$YES_INPUT"

install_new() { run "$NO_INPUT" env WT_SOURCE="$ROOT" WT_NAME=demo WT_COMMIT=y bash "$INSTALLER" --yes; }
update() { run "$NO_INPUT" env WT_SOURCE="$ROOT" bash "$INSTALLER" --yes; }
# uninstall: uninstall.sh makes no commit.
uninstall() {
    local before
    before=$(git -C "$REPO" rev-parse HEAD)
    run "$YES_INPUT" bash "$UNINSTALLER"
    [ "$(git -C "$REPO" rev-parse HEAD)" = "$before" ] || why "uninstall.sh made a commit"
}
# old_manifest: the manifest as install.sh wrote it before this task – only the
# comment, the answers of the installation, the template files and the installer file.
old_manifest() {
    local m="$REPO/.claude/workflow-template/manifest"
    grep -E '^(#|answer (PROFILE|PROJECT_NAME|COMM_LANG|CONTEXT_LANG|CODE_LANG) |file [0-9a-f]+ |installer [0-9a-f]+ \.claude/settings\.json$)' \
        "$m" > "$m.old"
    mv "$m.old" "$m"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm "manifest before update-settings-hook"
}
tail_log() { tail -5 "$LOG" | tr '\n' ' '; }

# set_settings <json>: the project replaces its settings.json and commits it.
set_settings() {
    printf '%s\n' "$1" > "$REPO/.claude/settings.json"
    git -C "$REPO" add -A && git -C "$REPO" commit -qm "project settings"
}

# check_settings <file> <python>: the python asserts about "data" (the parsed file);
# HAS_HOOK(data) – a SessionStart hook runs session-handoff.py. Prints the reason.
check_settings() {
    python3 - "$1" "$2" <<'PY' 2>&1
import json, sys
path, code = sys.argv[1], sys.argv[2]
def HAS_HOOK(d):
    entries = d.get("hooks", {}).get("SessionStart", [])
    return any("session-handoff.py" in str(h.get("command", ""))
               for e in entries for h in e.get("hooks", []))
try:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
except Exception as e:
    print(f"{path}: {e}")
    sys.exit(1)
try:
    ok = eval(code)
except Exception as e:
    ok = False
if not ok:
    print(f"{code} is false for {json.dumps(data)}")
    sys.exit(1)
PY
}
expect_settings() { # expect_settings <python>: the working tree file of $REPO
    local out
    out=$(check_settings "$REPO/.claude/settings.json" "$1") || why "${out:-check failed}"
}
expect_settings_committed() { # the file in the HEAD commit of $REPO
    local out f="$TMP/head-settings.$RANDOM"
    if git -C "$REPO" show HEAD:.claude/settings.json > "$f" 2>/dev/null; then
        out=$(check_settings "$f" "$1") || why "committed: ${out:-check failed}"
    else
        why "HEAD has no .claude/settings.json"
    fi
}

# require_hook <step>: uninstall checks make sense only when the step added the hook.
require_hook() {
    local out
    out=$(check_settings "$REPO/.claude/settings.json" 'HAS_HOOK(data)') \
        || why "$1 added no handoff hook, so uninstall has nothing to remove"
}

# --- 1. Update adds the hook and the threshold; the project keys stay ---
new_repo upd '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
set_settings '{"model": "opus"}'
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
expect_settings 'data.get("model") == "opus" and HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
expect_settings_committed 'HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
[ -z "$(git -C "$REPO" status --porcelain)" ] || why "the update left uncommitted changes"
case "$(git -C "$REPO" branch --show-current)" in
    feature/workflow-update-*) ;;
    *) why "the update commit is not on feature/workflow-update-*" ;;
esac
check_settings <(git -C "$REPO" show main:.claude/settings.json) 'not HAS_HOOK(data)' >/dev/null \
    || why "the update changed main"
result new "update adds the hook and autoCompactWindow 400000 to settings.json, keeps the project key, commits on the update branch"

grep -q 'settings\.json' "$LOG" || why "the summary does not name .claude/settings.json: $(tail_log)"
result new "the summary of the update names .claude/settings.json"

require_hook update
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus"}'
result new "uninstall after the update leaves only the project key in settings.json"

# --- 2. Update keeps the own threshold of the project ---
new_repo upd-own '{"model": "opus", "autoCompactWindow": 200000}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
set_settings '{"model": "opus", "autoCompactWindow": 200000}'
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
expect_settings 'HAS_HOOK(data) and data.get("autoCompactWindow") == 200000 and data.get("model") == "opus"'
result new "update adds the hook and keeps the own autoCompactWindow 200000 of the project"

require_hook update
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus", "autoCompactWindow": 200000}'
result new "uninstall removes the hook and keeps the own autoCompactWindow of the project"

# --- 3. Nothing to update when the hook and the threshold are there ---
new_repo nothing '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
grep -q 'Nothing to update' "$LOG" || why "no 'Nothing to update': $(tail_log)"
[ "$(git -C "$REPO" branch --show-current)" = main ] || why "the update left main"
[ -z "$(git -C "$REPO" branch --list 'feature/workflow-update-*')" ] || why "an update branch was created"
grep -q 'settings\.json' "$LOG" && why "the output names settings.json though nothing changed: $(tail_log)"
result keep "update of a project with the hook and the threshold says 'Nothing to update', names no settings.json, creates no branch"

# --- 4. Take-over adds the hook and the threshold ---
new_repo takeover '{"model": "opus"}'
mkdir -p "$REPO/.claude/skills/meta" "$REPO/.context"
echo "meta" > "$REPO/.claude/skills/meta/cc-commit.md"
echo "v1 claude" > "$REPO/CLAUDE.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "v1 workflow"
run "$NO_INPUT" env WT_SOURCE="$ROOT" WT_NAME=demo bash "$INSTALLER" --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "take-over failed: $(tail_log)"
expect_settings 'data.get("model") == "opus" and HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
result new "take-over adds the hook and autoCompactWindow 400000, keeps the project key"

grep -q 'settings\.json' "$LOG" || why "the summary does not name .claude/settings.json: $(tail_log)"
result new "the summary of the take-over names .claude/settings.json"

require_hook take-over
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus"}'
result new "uninstall after the take-over leaves only the project key in settings.json"

# --- 5. Uninstall after a new installation into a project settings.json ---
new_repo merged '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
expect_settings 'HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
result keep "a new installation merges the hook and the threshold into the project settings.json"

uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus"}'
result new "uninstall after a new installation leaves only the project key in settings.json"

# --- 6. Own hooks of the project stay ---
OWN_HOOKS='{"hooks": {"SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]}]}}'
new_repo own-hooks "$OWN_HOOKS"
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings "data == $OWN_HOOKS"
result new "uninstall keeps the own SessionStart hook of the project and removes only the handoff hook"

# --- 7. A file of the installer that the project extended ---
new_repo extended
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
python3 - "$REPO/.claude/settings.json" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
d["model"] = "opus"
open(p, "w", encoding="utf-8").write(json.dumps(d, indent=2) + "\n")
PY
git -C "$REPO" add -A && git -C "$REPO" commit -qm "project key"
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus"}'
result new "uninstall keeps the extended installer settings.json with only the project key"

# --- 8. A file of the installer that nobody changed goes ---
new_repo untouched
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
[ ! -e "$REPO/.claude/settings.json" ] || why "settings.json is left: $(cat "$REPO/.claude/settings.json")"
result keep "uninstall deletes the unchanged settings.json the installer created"

# --- 9. A threshold the project changed after the installation stays ---
new_repo changed-threshold '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
python3 - "$REPO/.claude/settings.json" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
d["autoCompactWindow"] = 300000
open(p, "w", encoding="utf-8").write(json.dumps(d, indent=2) + "\n")
PY
git -C "$REPO" add -A && git -C "$REPO" commit -qm "own threshold"
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data.get("autoCompactWindow") == 300000 and data.get("model") == "opus"'
result keep "uninstall keeps autoCompactWindow the project changed after the installation"

# --- 10. A settings.json that is not JSON: the update goes on and says what to do ---
new_repo broken '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
set_settings '{ broken'
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
[ "$(cat "$REPO/.claude/settings.json")" = '{ broken' ] || why "the broken settings.json was changed"
result keep "update does not fail on a settings.json that is not JSON and leaves it as is"

grep -q 'Handoff after compaction' "$LOG" || why "no note about the hook by hand: $(tail_log)"
result new "the summary of that update says to add the hook by hand (Handoff after compaction)"

# --- 11. The own threshold 400000 of the project stays after uninstall ---
new_repo own-400k '{"model": "opus", "autoCompactWindow": 400000}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
require_hook install
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus", "autoCompactWindow": 400000}'
result new "uninstall keeps autoCompactWindow 400000 the project had before the installation"

# --- 12. A project installed before this task: the hook goes, the threshold stays ---
new_repo old-install '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
old_manifest
require_hook install
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings 'data == {"model": "opus", "autoCompactWindow": 400000}'
result new "uninstall of an older installation removes the hook and keeps autoCompactWindow"

# --- 13. An older installation with the hook and the threshold: nothing to update ---
new_repo old-nothing '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
old_manifest
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
grep -q 'Nothing to update' "$LOG" || why "no 'Nothing to update': $(tail_log)"
[ -z "$(git -C "$REPO" branch --list 'feature/workflow-update-*')" ] || why "an update branch was created"
result keep "update of an older installation with the hook and the threshold says 'Nothing to update'"

# --- 14. Update creates a missing settings.json ---
new_repo upd-missing '{"model": "opus"}'
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
git -C "$REPO" rm -q .claude/settings.json && git -C "$REPO" commit -qm "no settings"
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
expect_settings_committed 'HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
result new "update creates a missing settings.json with the hook and the threshold and commits it"

# --- 15. Take-over creates a missing settings.json ---
new_repo takeover-missing
mkdir -p "$REPO/.claude/skills/meta"
echo "meta" > "$REPO/.claude/skills/meta/cc-commit.md"
echo "v1 claude" > "$REPO/CLAUDE.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "v1 workflow"
run "$NO_INPUT" env WT_SOURCE="$ROOT" WT_NAME=demo bash "$INSTALLER" --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "take-over failed: $(tail_log)"
expect_settings 'HAS_HOOK(data) and data.get("autoCompactWindow") == 400000'
result new "take-over creates a missing settings.json with the hook and the threshold"

# --- 16. Take-over with a settings.json that is not JSON ---
new_repo takeover-broken '{ broken'
mkdir -p "$REPO/.claude/skills/meta"
echo "meta" > "$REPO/.claude/skills/meta/cc-commit.md"
echo "v1 claude" > "$REPO/CLAUDE.md"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "v1 workflow"
run "$NO_INPUT" env WT_SOURCE="$ROOT" WT_NAME=demo bash "$INSTALLER" --take-over --yes .claude/skills/meta
[ "$RC" -eq 0 ] || why "take-over failed: $(tail_log)"
[ "$(cat "$REPO/.claude/settings.json")" = '{ broken' ] || why "the broken settings.json was changed"
result keep "take-over does not fail on a settings.json that is not JSON and leaves it as is"

grep -q 'Handoff after compaction' "$LOG" || why "no note about the hook by hand: $(tail_log)"
result new "the summary of that take-over says to add the hook by hand (Handoff after compaction)"

# --- 17. Update with a settings.json that is a symlink ---
new_repo upd-link
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
git -C "$REPO" rm -q .claude/settings.json
echo '{"model": "opus"}' > "$REPO/.claude/my-settings.json"
ln -s my-settings.json "$REPO/.claude/settings.json"
git -C "$REPO" add -A && git -C "$REPO" commit -qm "settings link"
update
[ "$RC" -eq 0 ] || why "update failed: $(tail_log)"
[ -L "$REPO/.claude/settings.json" ] || why "the symlink is replaced"
[ "$(cat "$REPO/.claude/my-settings.json")" = '{"model": "opus"}' ] || why "the target of the symlink was changed"
result keep "update does not fail on a symlink settings.json and leaves it and its target as is"

grep -q 'Handoff after compaction' "$LOG" || why "no note about the hook by hand: $(tail_log)"
result new "the summary of that update says to add the hook by hand (Handoff after compaction)"

# --- 18. Other hook events of the project stay ---
OTHER_HOOKS='{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo pre"}]}]}}'
new_repo other-hooks "$OTHER_HOOKS"
install_new
[ "$RC" -eq 0 ] || why "install failed: $(tail_log)"
require_hook install
uninstall
[ "$RC" -eq 0 ] || why "uninstall failed: $(tail_log)"
expect_settings "data == $OTHER_HOOKS"
result new "uninstall removes the empty SessionStart and keeps the other hook events of the project"

exit $STATUS
