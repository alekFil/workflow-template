#!/bin/bash

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Check dependencies
if ! command -v git &>/dev/null; then
    echo -e "${RED}Error:${NC} git is required but not found."
    exit 1
fi

# Check: current directory is the root of a git repository
if [ ! -d ".git" ]; then
    echo -e "${RED}Error:${NC} current directory is not the root of a git repository."
    exit 1
fi

# Use /dev/tty for the answer when running via curl | bash; fall back to stdin in
# non-TTY environments (CI, Docker, testing).
if ( </dev/tty ) 2>/dev/null; then
    TTY=/dev/tty
else
    TTY=/dev/stdin
fi

# The project documents stay: ADRs and the product file, at the places of
# workflow.conf (read before it goes).
DOC_PATHS=()
for key in DECISIONS_DIR PRODUCT_FILE; do
    value=$(sed -n "s/^$key=//p" .claude/workflow.conf 2>/dev/null | tail -1 | sed -e "s/^['\"]//" -e "s/['\"]\$//")
    if [ -z "$value" ]; then
        [ "$key" = DECISIONS_DIR ] && value=docs/decisions || value=docs/product.md
    fi
    # find -path below matches the plain relative form only.
    value=${value#./}
    while [ "$value" != "${value%/}" ]; do value=${value%/}; done
    [ -n "$value" ] && [ "$value" != none ] && [ -e "$value" ] && DOC_PATHS+=("$value")
done

# With the install manifest only the files the template installed leave .claude/;
# the project's own files there stay. Without it (an older installation) the whole
# .claude/ goes, as before.
MANIFEST=".claude/workflow-template/manifest"
SETTINGS=".claude/settings.json"
SETTINGS_BY_INSTALLER=false
TO_DELETE=()
TEMPLATE_FILES=()
if [ -f "$MANIFEST" ]; then
    while read -r kind hash path; do
        case "$kind" in
            file) ;;
            # A file the installer created: removed only if nobody changed it.
            installer)
                [ "$path" = "$SETTINGS" ] && SETTINGS_BY_INSTALLER=true
                [ -f "$path" ] && [ "$(git hash-object -- "$path")" = "$hash" ] || continue ;;
            *) continue ;;
        esac
        [ "$path" = "WORKFLOW.md" ] && continue
        { [ -e "$path" ] || [ -L "$path" ]; } && TEMPLATE_FILES+=("$path")
    done < "$MANIFEST"
    TO_DELETE+=(".claude/workflow-template/")
    [ -f ".claude/workflow.conf" ] && TO_DELETE+=(".claude/workflow.conf")
else
    [ -d ".claude" ] && TO_DELETE+=(".claude/")
fi

# .claude/settings.json that stays: the handoff hook leaves it, and
# "autoCompactWindow" if the installer added it (the manifest line "installer-key")
# and the value is still 400000. The keys of the project stay. The cleaned copy is
# written now and applied after the confirmation. SETTINGS_ACTION: clean, delete (the
# installer's file has nothing else), manual (a symlink, not JSON, no python3) or
# empty (nothing to remove).
SETTINGS_ACTION=""
SETTINGS_TMP=""
if [ -f "$MANIFEST" ] && { [ -e "$SETTINGS" ] || [ -L "$SETTINGS" ]; } \
    && [[ " ${TEMPLATE_FILES[*]} " != *" $SETTINGS "* ]]; then
    if [ -L "$SETTINGS" ] || [ ! -f "$SETTINGS" ] || ! command -v python3 >/dev/null 2>&1; then
        SETTINGS_ACTION=manual
    else
        WINDOW=false
        grep -qxF "installer-key autoCompactWindow $SETTINGS" "$MANIFEST" && WINDOW=true
        SETTINGS_TMP=$(mktemp "${TMPDIR:-/tmp}/wt-settings-XXXXXX")
        trap 'rm -f "$SETTINGS_TMP"' EXIT
        # Inline, not session-handoff.py: the project may have an older copy of it.
        SETTINGS_ACTION=$(python3 - "$SETTINGS" "$SETTINGS_TMP" "$WINDOW" "$SETTINGS_BY_INSTALLER" <<'PY'
import json
import sys

SCRIPT = ".claude/scripts/session-handoff.py"
COMPACT_WINDOW = 400_000
path, out = sys.argv[1], sys.argv[2]
window, by_installer = sys.argv[3] == "true", sys.argv[4] == "true"
try:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
except (OSError, ValueError):
    sys.exit(1)
if not isinstance(data, dict):
    sys.exit(1)
before = json.dumps(data)


def handoff(hook):
    return isinstance(hook, dict) and SCRIPT in str(hook.get("command", ""))


hooks = data.get("hooks")
if isinstance(hooks, dict) and isinstance(hooks.get("SessionStart"), list):
    entries = []
    for entry in hooks["SessionStart"]:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            kept = [hook for hook in entry["hooks"] if not handoff(hook)]
            if entry["hooks"] and not kept:
                continue
            entry = dict(entry, hooks=kept)
        entries.append(entry)
    if entries:
        hooks["SessionStart"] = entries
    else:
        del hooks["SessionStart"]
    if not hooks:
        del data["hooks"]
value = data.get("autoCompactWindow")
if window and type(value) is int and value == COMPACT_WINDOW:
    del data["autoCompactWindow"]
if json.dumps(data) == before:
    sys.exit(0)
if by_installer and not data:
    print("delete")
    sys.exit(0)
with open(out, "w", encoding="utf-8") as f:
    f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
print("clean")
PY
        ) || SETTINGS_ACTION=manual
    fi
fi
# ADRs or the product file inside .context/ stay: .context/ goes around them.
CONTEXT_KEEP=()
for value in "${DOC_PATHS[@]}"; do
    case "$value" in .context/*) CONTEXT_KEEP+=("$value") ;; esac
done
# Without workflow.conf the places are unknown: a .context/ with none of the workflow
# places is what an earlier run kept around the project documents, and it stays.
CONTEXT_OWN=false
for own in tasks notes history discussions blueprint.md status.md; do
    [ -e ".context/$own" ] && CONTEXT_OWN=true
done
if [ -d ".context" ] && [ ${#CONTEXT_KEEP[@]} -eq 0 ] \
    && { [ -f .claude/workflow.conf ] || [ "$CONTEXT_OWN" = true ]; }; then
    TO_DELETE+=(".context/")
fi
[ -f "CLAUDE.md" ]   && TO_DELETE+=("CLAUDE.md")
[ -f "WORKFLOW.md" ] && TO_DELETE+=("WORKFLOW.md")

if [ ${#TO_DELETE[@]} -eq 0 ] && [ ${#TEMPLATE_FILES[@]} -eq 0 ] && [ ${#CONTEXT_KEEP[@]} -eq 0 ]; then
    echo "No assistant files found – nothing to remove."
    exit 0
fi

echo -e "${YELLOW}workflow-template – removing assistant${NC}"
echo ""

# Show full list before confirmation
echo "Will be removed:"
for item in "${TO_DELETE[@]}"; do
    echo "  $item"
done
[ ${#TEMPLATE_FILES[@]} -gt 0 ] && echo "  ${#TEMPLATE_FILES[@]} template files in .claude/ (from the install manifest)"
[ "$SETTINGS_ACTION" = clean ] && echo "  the handoff hook and the threshold of the installer from $SETTINGS (its other keys stay)"
[ "$SETTINGS_ACTION" = delete ] && echo "  $SETTINGS (the installer created it; nothing else is left in it)"
[ ${#CONTEXT_KEEP[@]} -gt 0 ] && echo "  .context/ except the project documents: ${CONTEXT_KEEP[*]}"
[ -f ".gitignore" ] && echo ""
[ -f ".gitignore" ] && echo "The # workflow-template block will be removed from .gitignore."
[ -f ".git/info/exclude" ] && echo "The # workflow-template block will be removed from .git/info/exclude."

echo ""
read -p "Continue? [y/N]: " CONFIRM <"$TTY"
if [[ "$CONFIRM" != "y" && "$CONFIRM" != "Y" ]]; then
    echo "Cancelled."
    exit 0
fi

echo ""

# .context/ around the kept documents, before workflow.conf goes: an interrupted run
# still knows the places on the next run. Nothing leaves the project.
if [ ${#CONTEXT_KEEP[@]} -gt 0 ]; then
    KEEP_ARGS=()
    for value in "${CONTEXT_KEEP[@]}"; do
        KEEP_ARGS+=(! -path "$value" ! -path "$value/*")
    done
    # Files first; then the folders this left empty, except the kept ones. Folders on
    # the way to a kept path are not empty.
    find .context -mindepth 1 ! -type d "${KEEP_ARGS[@]}" -delete
    find .context -mindepth 1 -depth -type d -empty "${KEEP_ARGS[@]}" -delete
fi

# .claude/settings.json before the manifest goes: an interrupted run still knows
# whose threshold it is on the next run.
case "$SETTINGS_ACTION" in
    clean) cat "$SETTINGS_TMP" > "$SETTINGS" ;;
    delete) rm -f "$SETTINGS" ;;
esac

# Remove files and directories
for item in "${TEMPLATE_FILES[@]}" "${TO_DELETE[@]}"; do
    rm -rf "$item"
done
# Directories the removal left empty.
[ -d ".claude" ] && find .claude -depth -type d -empty -exec rmdir {} \;

# Clean workflow-template block from .gitignore
if [ -f ".gitignore" ]; then
    sed -i.bak '/^# workflow-template:start$/,/^# workflow-template:end$/d' .gitignore && rm -f .gitignore.bak
fi

# Clean workflow-template block from .git/info/exclude
if [ -f ".git/info/exclude" ]; then
    sed -i.bak '/^# workflow-template:start$/,/^# workflow-template:end$/d' .git/info/exclude && rm -f .git/info/exclude.bak
fi

echo -e "${GREEN}Done.${NC} Assistant files removed."
if [ "$SETTINGS_ACTION" = manual ]; then
    echo -e "${YELLOW}Note:${NC} $SETTINGS is not changed (a symlink, not JSON, or no python3)."
    echo "Remove the SessionStart hook that runs .claude/scripts/session-handoff.py by hand."
fi
if [ -d ".claude" ]; then
    echo "Kept in .claude/ – files the template did not install:"
    find .claude -type f | LC_ALL=C sort | sed 's/^/  /'
fi
if [ ${#DOC_PATHS[@]} -gt 0 ]; then
    echo "Project documents are kept – remove them manually if needed:"
    printf '  %s\n' "${DOC_PATHS[@]}"
fi
echo "Changes are not committed – stage and commit manually if needed."
