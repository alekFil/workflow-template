#!/bin/bash
# Checks that install.sh adds missing files to docs/ and keeps existing ones.
# Usage: bash scripts/tests/install-docs.sh [path to install.sh]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INSTALLER="${1:-$ROOT/scripts/install.sh}"
INSTALLER="$(cd "$(dirname "$INSTALLER")" && pwd)/$(basename "$INSTALLER")"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-install-docs-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

fail() { echo "FAIL: $CASE: $1" >&2; exit 1; }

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

# Profile, name, remote, language, hide files, hide commits, commit, branches, merge,
# confirmation.
ANSWERS=(project demo "" one n n n trunk local y)

new_repo empty
install "${ANSWERS[@]}"
while IFS= read -r -d '' src; do
    path="docs/${src#"$ROOT/template/docs/"}"
    [ -f "$REPO_DIR/$path" ] || fail "$path is missing"
done < <(find "$ROOT/template/docs" -type f -print0)

new_repo existing
mkdir "$REPO_DIR/docs"
echo "owner product" > "$REPO_DIR/docs/product.md"
echo "owner notes" > "$REPO_DIR/docs/my notes.md"
install y "${ANSWERS[@]}"
[ "$(cat "$REPO_DIR/docs/product.md")" = "owner product" ] || fail "product.md was overwritten"
[ "$(cat "$REPO_DIR/docs/my notes.md")" = "owner notes" ] || fail "an owner file changed"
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
grep -q '^# demo ' "$REPO_DIR/CLAUDE.md" || fail "placeholders in CLAUDE.md are not filled"

echo "OK: install-docs"
