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
    [ "$value" != none ] && [ -e "$value" ] && DOC_PATHS+=("$value")
done

# With the install manifest only the files the template installed leave .claude/;
# the project's own files there stay. Without it (an older installation) the whole
# .claude/ goes, as before.
MANIFEST=".claude/workflow-template/manifest"
TO_DELETE=()
TEMPLATE_FILES=()
if [ -f "$MANIFEST" ]; then
    while read -r kind hash path; do
        case "$kind" in
            file) ;;
            # A file the installer created: removed only if nobody changed it.
            installer) [ -f "$path" ] && [ "$(git hash-object -- "$path")" = "$hash" ] || continue ;;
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
[ -d ".context" ]    && TO_DELETE+=(".context/")
[ -f "CLAUDE.md" ]   && TO_DELETE+=("CLAUDE.md")
[ -f "WORKFLOW.md" ] && TO_DELETE+=("WORKFLOW.md")

if [ ${#TO_DELETE[@]} -eq 0 ] && [ ${#TEMPLATE_FILES[@]} -eq 0 ]; then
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
if [ -d ".claude" ]; then
    echo "Kept in .claude/ – files the template did not install:"
    find .claude -type f | LC_ALL=C sort | sed 's/^/  /'
fi
if [ ${#DOC_PATHS[@]} -gt 0 ]; then
    echo "Project documents are kept – remove them manually if needed:"
    printf '  %s\n' "${DOC_PATHS[@]}"
fi
echo "Changes are not committed – stage and commit manually if needed."
