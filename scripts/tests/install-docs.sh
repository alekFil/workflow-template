#!/bin/bash
# Checks that install.sh adds missing files to docs/ and .context/ and keeps the
# owner's files there and the owner's CLAUDE.md.
# Usage: bash scripts/tests/install-docs.sh [path to install.sh]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="${1:-$ROOT/scripts/install.sh}"
INSTALLER="$(cd "$(dirname "$INSTALLER")" && pwd)/$(basename "$INSTALLER")"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-install-docs-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

FAILED=0
fail() { echo "FAIL: $CASE: $1" >&2; FAILED=1; }

# A cp that rejects no-clobber flags and passes other calls to the real cp.
REAL_CP=$(command -v cp)
mkdir "$TMP/bin"
cat > "$TMP/bin/cp" <<SHIM
#!/bin/bash
for arg in "\$@"; do
    case "\$arg" in
        --no-clobber|-n*|-[!-]*n*) echo "FORBIDDEN_CP: cp \$*" >&2; exit 1 ;;
    esac
done
exec "$REAL_CP" "\$@"
SHIM
chmod +x "$TMP/bin/cp"

new_repo() {
    CASE="$1"
    REPO_DIR="$TMP/$1"
    git init -q "$REPO_DIR"
}

# install <answer>...: one answer per installer question.
# setsid drops the terminal: otherwise install.sh reads answers from /dev/tty.
install() {
    local log="$TMP/$CASE.log"
    (
        cd "$REPO_DIR" || exit 1
        printf '%s\n' "$@" | PATH="$TMP/bin:$PATH" WT_SOURCE="$ROOT" \
            perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die $!' bash "$INSTALLER"
    ) > "$log" 2>&1 && grep -q 'Done!' "$log" || { cat "$log" >&2; fail "installer did not finish"; }
}

# expect_file <path> <content>
expect_file() {
    [ "$(cat "$REPO_DIR/$1" 2>/dev/null)" = "$2" ] || fail "$1 was changed or deleted"
}

# expect_missing <path>
expect_missing() {
    [ ! -e "$REPO_DIR/$1" ] || fail "$1 should not be created"
}

add_owner_docs() {
    mkdir -p "$REPO_DIR/docs/decisions"
    echo "owner product" > "$REPO_DIR/docs/product.md"
    echo "owner notes" > "$REPO_DIR/docs/my notes.md"
    echo "owner decision" > "$REPO_DIR/docs/decisions/2026-01-01-owner.md"
}

expect_owner_docs() {
    expect_file docs/product.md "owner product"
    expect_file "docs/my notes.md" "owner notes"
    expect_file docs/decisions/2026-01-01-owner.md "owner decision"
}

# Profile, name, remote, language, hide files, hide commits, commit, branches, merge,
# confirmation.
ANSWERS=(project demo "" one n n n trunk local y)
# Profile, name, remote, code repository, language, hide commits, commit, branches,
# merge, confirmation.
OWN_OSS_ANSWERS=(own-oss demo "" "" one n n trunk local y)
# Profile, name, remote, fork, upstream, upstream branch, language, hide commits,
# commit, confirmation.
CONTRIBUTION_ANSWERS=(contribution demo "" "" https://example.com/lib.git "" one n n y)

new_repo empty
install "${ANSWERS[@]}"
while IFS= read -r -d '' src; do
    path="docs/${src#"$ROOT/template/docs/"}"
    [ -f "$REPO_DIR/$path" ] || fail "$path is missing"
done < <(find "$ROOT/template/docs" -type f -print0)

new_repo existing
add_owner_docs
install y "${ANSWERS[@]}"
expect_owner_docs
[ -f "$REPO_DIR/docs/decisions/README.md" ] || fail "decisions/README.md is missing"

new_repo broken-link
mkdir "$REPO_DIR/docs"
ln -s missing.md "$REPO_DIR/docs/product.md"
install y "${ANSWERS[@]}"
[ -L "$REPO_DIR/docs/product.md" ] || fail "the link was replaced"
[ ! -e "$REPO_DIR/docs/missing.md" ] || fail "the file was written through the link"

new_repo linked-claude
echo "shared" > "$TMP/shared.txt"
ln -s ../shared.txt "$REPO_DIR/CLAUDE.md"
install y "${ANSWERS[@]}"
[ -L "$REPO_DIR/CLAUDE.md" ] || fail "the CLAUDE.md link was replaced"
expect_file CLAUDE.md "shared"
grep -q '^# demo ' "$REPO_DIR/.claude/workflow-template/CLAUDE.md.installed" \
    || fail "placeholders in the installed CLAUDE.md copy are not filled"
grep -q 'CLAUDE.md is kept' "$TMP/$CASE.log" || fail "the installer did not report the kept CLAUDE.md"

new_repo existing-context
mkdir -p "$REPO_DIR/.context/tasks"
echo "owner blueprint" > "$REPO_DIR/.context/blueprint.md"
echo "owner task" > "$REPO_DIR/.context/tasks/my-task.md"
install y "${ANSWERS[@]}"
expect_file .context/blueprint.md "owner blueprint"
expect_file .context/tasks/my-task.md "owner task"
[ -f "$REPO_DIR/.context/discussions/.gitkeep" ] || fail "missing .context/ files are not added"
grep -q '^# demo ' "$REPO_DIR/CLAUDE.md" || fail "placeholders in CLAUDE.md are not filled"

new_repo own-oss-empty
install "${OWN_OSS_ANSWERS[@]}"
grep -q '^# demo' "$REPO_DIR/docs/product.md" || fail "docs/product.md is missing or not filled"
expect_missing docs/decisions

new_repo own-oss-existing
add_owner_docs
install y "${OWN_OSS_ANSWERS[@]}"
expect_owner_docs
expect_missing docs/decisions/README.md

new_repo contribution-empty
install "${CONTRIBUTION_ANSWERS[@]}"
expect_missing docs

new_repo contribution-existing
add_owner_docs
install y "${CONTRIBUTION_ANSWERS[@]}"
expect_owner_docs
expect_missing docs/decisions/README.md

new_repo owner-text
mkdir "$REPO_DIR/docs"
echo "owner backup" > "$REPO_DIR/CLAUDE.md.bak"
echo "owner backup" > "$REPO_DIR/docs/product.md.bak"
echo "owner {PROJECT_NAME}" > "$REPO_DIR/docs/guide.md"
install y "${ANSWERS[@]}"
expect_file CLAUDE.md.bak "owner backup"
expect_file docs/product.md.bak "owner backup"
expect_file docs/guide.md "owner {PROJECT_NAME}"

[ "$FAILED" -eq 0 ] || exit 1
echo "OK: install-docs"
