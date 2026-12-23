#!/bin/bash
set -e

REPO="https://github.com/alekFil/workflow-template"
# Template source: a branch or tag of $REPO (WT_REF), or a local clone (WT_SOURCE).
# Examples:
#   curl -fsSL .../<ref>/scripts/install.sh | WT_REF=<ref> bash
#   WT_SOURCE=~/projects/workflow-template bash ~/projects/workflow-template/scripts/install.sh
# The same script installs the workflow into a new project and updates a project that
# has the install manifest.
#   --yes        no questions: the installation takes the answers from the WT_*
#                variables (SETUP.md), the update and the take-over take the defaults
#   --take-over [<old path>...]
#                bring a project with an older workflow without the manifest to the
#                template: the template files replace the project's copies, the
#                listed old paths are deleted
WT_REF="${WT_REF:-main}"
WT_SOURCE="${WT_SOURCE:-}"
BLUE='\033[0;34m'
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

die() { echo -e "${RED}Error:${NC} $*"; exit 1; }

ASSUME_YES=false
TAKE_OVER=false
OLD_PATHS=()
for arg in "$@"; do
    case "$arg" in
        --yes|-y) ASSUME_YES=true ;;
        --take-over) TAKE_OVER=true ;;
        -*) die "unknown argument: $arg (expected: --yes, --take-over)" ;;
        *) OLD_PATHS+=("$arg") ;;
    esac
done
if [ ${#OLD_PATHS[@]} -gt 0 ] && [ "$TAKE_OVER" = false ]; then
    die "paths are accepted only with --take-over: ${OLD_PATHS[*]}"
fi

# Use /dev/tty for interactive input when running via curl | bash;
# fall back to stdin in non-TTY environments (CI, Docker, testing).
if ( </dev/tty ) 2>/dev/null; then
    TTY=/dev/tty
else
    TTY=/dev/stdin
fi

# Check dependencies
DEPS="git"
[ -z "$WT_SOURCE" ] && DEPS="git curl tar"
for cmd in $DEPS; do
    if ! command -v "$cmd" &>/dev/null; then
        echo -e "${RED}Error:${NC} $cmd is required but not found."
        exit 1
    fi
done

# The install manifest: the answers of the installation, the files the template owns
# with their hashes, and the template CLAUDE.md as installed (for the update diff).
MANIFEST_DIR=".claude/workflow-template"
MANIFEST="$MANIFEST_DIR/manifest"
CLAUDE_BASE="$MANIFEST_DIR/CLAUDE.md.installed"
CONF=".claude/workflow.conf"

# A workflow installed before the manifest: workflow.conf, or the files of v1. The
# project's own .claude/skills/ alone is not a workflow.
has_old_workflow() { [ -e "$CONF" ] || [ -e .claude/skills/meta ] || [ -e .claude/index.md ]; }

# Check: current directory is the root of a git repository. In a linked worktree
# .git is a file, not a directory. A new installation with --yes runs "git init"
# itself, after the answers are checked, but not inside another repository: a
# subdirectory of a project must not get a nested repository.
GIT_INIT=false
if [ ! -e ".git" ]; then
    if [ "$ASSUME_YES" = true ] && [ "$TAKE_OVER" = false ] && [ ! -f "$MANIFEST" ] && ! has_old_workflow \
        && ! git rev-parse --git-dir >/dev/null 2>&1; then
        GIT_INIT=true
    else
        echo -e "${RED}Error:${NC} current directory is not the root of a git repository."
        echo "Run first: git init"
        exit 1
    fi
fi

TMPDIR_WT=$(mktemp -d /tmp/workflow-template-XXXXXX)
UPDATE_STARTED=false
UPDATE_BRANCH=""
# The branch (or the commit of a detached HEAD) the run started on, and the base of
# the update branch. SWITCHED – the run checked out the base (goto_base).
PREV_REF=""
BASE_NAME=""
SWITCHED=false
# What "git clean" of the undo command covers: the paths the run may create.
UNDO_PATHS=".claude WORKFLOW.md"
UNDO_NOTE=""
cleanup() {
    local rc=$?
    rm -rf "$TMPDIR_WT"
    if [ "$rc" -ne 0 ] && [ "$UPDATE_STARTED" = true ]; then
        echo -e "${RED}The update stopped halfway.${NC} The working tree was clean before it; to undo:"
        if [ -n "$UPDATE_BRANCH" ]; then
            echo "  git checkout -f $PREV_REF && git clean -fd -- $UNDO_PATHS && git branch -D $UPDATE_BRANCH"
        else
            echo "  git checkout -f -- . && git clean -fd -- $UNDO_PATHS"
        fi
        [ -n "$UNDO_NOTE" ] && echo "$UNDO_NOTE"
    elif [ "$SWITCHED" = true ] && [ "$UPDATE_STARTED" = false ] && [ -z "$UPDATE_BRANCH" ]; then
        # Nothing changed on the base: go back to the branch of the start. After a
        # finished update UPDATE_STARTED is false again, but the update branch is set.
        git checkout -q "$PREV_REF" || echo "Return to your branch: git checkout $PREV_REF"
    fi
}
trap cleanup EXIT

# Fill placeholders. Values are escaped for sed; "-i.bak" works with GNU and BSD sed.
sed_escape() { printf '%s' "$1" | sed -e 's/[&|\\]/\\&/g'; }
sed_inplace() {
    local expr="$1"; shift
    local f
    for f in "$@"; do
        sed -i.bak -e "$expr" "$f" && rm -f "$f.bak"
    done
}

# Put the template into $TMPDIR_WT and set TEMPLATE_DIR: from a local clone or from a
# downloaded archive.
fetch_template() {
    if [ -n "$WT_SOURCE" ]; then
        if [ ! -d "$WT_SOURCE/template" ]; then
            echo -e "${RED}Error:${NC} $WT_SOURCE/template not found."
            exit 1
        fi
        echo "Copying template from $WT_SOURCE..."
        TEMPLATE_DIR="$TMPDIR_WT/template"
        mkdir "$TEMPLATE_DIR"
        cp -a "$WT_SOURCE/template/." "$TEMPLATE_DIR"
        return 0
    fi
    echo "Downloading template ($WT_REF)..."
    local max_attempts=3 retry_delay=5 ok=false attempt
    for attempt in $(seq 1 $max_attempts); do
        # archive/<ref> resolves both branches and tags
        if curl -fsSL "${REPO}/archive/${WT_REF}.tar.gz" -o "$TMPDIR_WT/src.tar.gz"; then
            ok=true
            break
        fi
        if [ "$attempt" -lt "$max_attempts" ]; then
            echo -e "${YELLOW}Warning:${NC} download failed, retrying in ${retry_delay}s... (${attempt}/${max_attempts})"
            sleep "$retry_delay"
        fi
    done
    if [ "$ok" = false ]; then
        echo -e "${RED}Error:${NC} failed to download template ($WT_REF) after ${max_attempts} attempts."
        exit 1
    fi
    # The top-level folder name depends on the ref (GitHub strips "v" from tags),
    # so extract everything and locate template/ instead of guessing the name.
    tar xzf "$TMPDIR_WT/src.tar.gz" -C "$TMPDIR_WT"
    TEMPLATE_DIR=$(find "$TMPDIR_WT" -mindepth 2 -maxdepth 2 -type d -name template | head -1)
    if [ -z "$TEMPLATE_DIR" ]; then
        echo -e "${RED}Error:${NC} template/ not found in the archive."
        exit 1
    fi
}

# Prepare the template in the temporary directory: edits and deletions there cannot
# touch the owner's files. Uses PROFILE, PROJECT_NAME, COMM_LANG, CONTEXT_LANG,
# CODE_LANG, BRANCH_MODEL, MERGE_MODE and the devmeta repositories.
# WORKFLOW.md is not filled: its reference table lists the placeholders themselves.
prepare_template() {
    echo "Filling placeholders..."
    local md_files=() f
    while IFS= read -r -d '' f; do
        md_files+=("$f")
    done < <(find "$TEMPLATE_DIR" -type f -name "*.md" ! -path "$TEMPLATE_DIR/WORKFLOW.md" -print0)
    sed_inplace "s|{PROJECT_NAME}|$(sed_escape "$PROJECT_NAME")|g" "${md_files[@]}"
    sed_inplace "s|{COMMUNICATION_LANGUAGE}|$(sed_escape "$COMM_LANG")|g" "${md_files[@]}"
    sed_inplace "s|{CONTEXT_LANGUAGE}|$(sed_escape "$CONTEXT_LANG")|g" "${md_files[@]}"
    sed_inplace "s|{CODE_COMMENTS_LANGUAGE}|$(sed_escape "$CODE_LANG")|g" "${md_files[@]}"
    TEMPLATE_CONF="$TEMPLATE_DIR/.claude/workflow.conf"
    sed_inplace "s|{BRANCH_MODEL}|$BRANCH_MODEL|;s|{MERGE_MODE}|$MERGE_MODE|" "$TEMPLATE_CONF"

    # Profile settings. DECISIONS_DIR and PRODUCT_FILE are settled before
    # (settle_docs_paths, or the project workflow.conf on an update).
    if [ "$PROFILE" != "project" ]; then
        set_conf CODE_DIR code
        set_conf CODE_REPO "${CODE_REPO:-}"
    fi
    if [ "$PROFILE" = "contribution" ]; then
        set_conf UPSTREAM_REPO "${UPSTREAM_REPO:-}"
        set_conf UPSTREAM_BRANCH "${UPSTREAM_BRANCH:-}"
    fi
    set_conf DECISIONS_DIR "$DECISIONS_DIR"
    set_conf PRODUCT_FILE "$PRODUCT_FILE"
    set_conf PROFILE "$PROFILE"
    prepare_docs
}
set_conf() { sed_inplace "s|^$1=.*|$1=$(sed_escape "$2")|" "$TEMPLATE_CONF"; }

# Move docs/ of the template out of it into DOCS_SRC, the ADR index and the product
# file at their places: DECISIONS_DIR and PRODUCT_FILE. Own-oss keeps public ADRs in
# the code repository, so the index is not copied there; "none" copies nothing.
prepare_docs() {
    DOCS_SRC="$TMPDIR_WT/docs-src"
    local stash="$TMPDIR_WT/docs-stash"
    rm -rf "$DOCS_SRC" "$stash"
    mkdir -p "$DOCS_SRC" "$stash"
    [ -d "$TEMPLATE_DIR/docs/decisions" ] && mv "$TEMPLATE_DIR/docs/decisions" "$stash/decisions"
    [ -f "$TEMPLATE_DIR/docs/product.md" ] && mv "$TEMPLATE_DIR/docs/product.md" "$stash/product.md"
    if [ -d "$TEMPLATE_DIR/docs" ]; then
        find "$TEMPLATE_DIR/docs" -depth -type d -empty -exec rmdir {} \;
        [ -d "$TEMPLATE_DIR/docs" ] && mv "$TEMPLATE_DIR/docs" "$DOCS_SRC/docs"
    fi
    if [ -d "$stash/decisions" ] && [ "$PROFILE" = "project" ] && [ "$DECISIONS_DIR" != none ]; then
        mkdir -p "$DOCS_SRC/$DECISIONS_DIR"
        cp -a "$stash/decisions/." "$DOCS_SRC/$DECISIONS_DIR/"
    fi
    if [ -f "$stash/product.md" ] && [ "$PRODUCT_FILE" != none ]; then
        mkdir -p "$DOCS_SRC/$(dirname "$PRODUCT_FILE")"
        cp "$stash/product.md" "$DOCS_SRC/$PRODUCT_FILE"
    fi
    true
}

# Files the template owns, relative to the directory $1, one per line, sorted.
owned_files() {
    (
        cd "$1"
        [ -f WORKFLOW.md ] && echo WORKFLOW.md
        for d in .claude/skills .claude/rules .claude/scripts .claude/runner; do
            [ -d "$d" ] && find "$d" -type f
        done
        true
    ) | LC_ALL=C sort
}

file_hash() { git hash-object -- "$1"; }

# The template block of .gitignore: template lines that are not already outside it.
# $1 – the lines of .gitignore outside the block.
gitignore_block() {
    local line
    echo "# workflow-template:start"
    while IFS= read -r line; do
        if [ -n "$line" ] && [[ "$line" != \#* ]] && ! grep -qxF -- "$line" <<< "$1"; then
            echo "$line"
        fi
    done < "$TEMPLATE_DIR/.gitignore"
    [ "$PROFILE" != "project" ] && echo "code/"
    echo "# workflow-template:end"
}

# Write the manifest to $1. $2 – the "file" and "installer" lines.
write_manifest() {
    {
        echo "# workflow-template install manifest. Written by install.sh, read by"
        echo "# install.sh (update) and uninstall.sh. Do not edit by hand."
        echo "answer PROFILE $PROFILE"
        echo "answer PROJECT_NAME $PROJECT_NAME"
        echo "answer COMM_LANG $COMM_LANG"
        echo "answer CONTEXT_LANG $CONTEXT_LANG"
        echo "answer CODE_LANG $CODE_LANG"
        [ -n "$2" ] && printf '%s\n' "$2"
        true
    } > "$1"
}

# A value from the manifest: "answer <KEY> <value>".
manifest_answer() { sed -n "s/^answer $1 //p" "$MANIFEST" | head -1; }
# manifest_hash <path> [<kind>]: the hash of a file in the manifest, empty if the file
# is not there. Kind: file (a template file, the default) or installer.
manifest_hash() {
    [ -f "$MANIFEST" ] || return 0
    awk -v p="$1" -v k="${2:-file}" '$1 == k { h = $2; sub(/^[^ ]+ [^ ]+ /, ""); if ($0 == p) { print h; exit } }' "$MANIFEST"
}
# .claude/settings.json: the SessionStart handoff hook and the compaction threshold
# (WORKFLOW.md, "Handoff after compaction"). The manifest line "installer <hash>
# <file>" marks a file the installer created; "installer-key autoCompactWindow
# <file>" marks the threshold the installer added, so uninstall.sh removes only its own.
SETTINGS_FILE=".claude/settings.json"
WINDOW_LINE="installer-key autoCompactWindow $SETTINGS_FILE"

# plan_settings [--hide-commits] [<old path>...]: the hook and the threshold for the
# installation, the update and the take-over. The template script merges them into a
# copy, $SETTINGS_NEW; the keys of the project stay. A settings file inside an old
# path of --take-over is deleted, so the plan starts without it. Sets:
#   SETTINGS        changed (apply the copy), same, or manual (a symlink, not a
#                   regular file, not JSON or no python3: the file stays)
#   SETTINGS_ADDED  what the script added, one per line: hook, autoCompactWindow
#   SETTINGS_LINES  the manifest lines of the file
plan_settings() {
    local hide=() old_h
    if [ "${1:-}" = --hide-commits ]; then hide=(--hide-commits); shift; fi
    SETTINGS_ADDED=""
    old_h=$(manifest_hash "$SETTINGS_FILE" installer)
    SETTINGS_LINES="${old_h:+installer $old_h $SETTINGS_FILE}"
    merge_settings "${hide[@]}" "$old_h" "$@"
    # The threshold: kept from the manifest, or the script added it.
    if { [ -f "$MANIFEST" ] && grep -qxF "$WINDOW_LINE" "$MANIFEST"; } \
        || grep -qx autoCompactWindow <<< "$SETTINGS_ADDED"; then
        SETTINGS_LINES+="${SETTINGS_LINES:+$'\n'}$WINDOW_LINE"
    fi
    true
}
# merge_settings [--hide-commits] <installer hash> [<old path>...]: the part of
# plan_settings that runs the script.
merge_settings() {
    local hide=() old_h old exists=true
    if [ "$1" = --hide-commits ]; then hide=(--hide-commits); shift; fi
    old_h="$1"
    shift
    SETTINGS=manual
    SETTINGS_NEW="$TMPDIR_WT/settings.json"
    for old in "$@"; do
        path_within "$SETTINGS_FILE" "$old" && exists=false
    done
    { [ -e "$SETTINGS_FILE" ] || [ -L "$SETTINGS_FILE" ]; } || exists=false
    if [ "$exists" = true ]; then
        { [ -f "$SETTINGS_FILE" ] && [ ! -L "$SETTINGS_FILE" ]; } || return 0
        cp "$SETTINGS_FILE" "$SETTINGS_NEW"
    fi
    command -v python3 >/dev/null 2>&1 || return 0
    SETTINGS_ADDED=$(python3 "$TEMPLATE_DIR/.claude/scripts/session-handoff.py" \
        --settings "$SETTINGS_NEW" "${hide[@]}") || { SETTINGS_ADDED=""; return 0; }
    if [ "$exists" = true ] && cmp -s "$SETTINGS_FILE" "$SETTINGS_NEW"; then
        SETTINGS=same
        return 0
    fi
    SETTINGS=changed
    # A new file, or the installer's file nobody changed: the installer owns it.
    if [ "$exists" = false ] || { [ -n "$old_h" ] && [ "$old_h" = "$(file_hash "$SETTINGS_FILE")" ]; }; then
        SETTINGS_LINES="installer $(file_hash "$SETTINGS_NEW") $SETTINGS_FILE"
    fi
}
# Apply the plan of plan_settings.
apply_settings() {
    [ "$SETTINGS" = changed ] || return 0
    mkdir -p "$(dirname "$SETTINGS_FILE")"
    cp "$SETTINGS_NEW" "$SETTINGS_FILE"
}
# The summary of the settings for the update and the take-over.
settings_report() {
    if [ "$SETTINGS" = changed ]; then
        local what
        what=$(sed -e 's/^hook$/the SessionStart handoff hook/' \
            -e 's/^autoCompactWindow$/"autoCompactWindow": 400000/' <<< "$SETTINGS_ADDED" \
            | paste -sd, - | sed 's/,/, /g')
        echo "$SETTINGS_FILE: added $what"
        echo "(WORKFLOW.md, \"Handoff after compaction\")."
    elif [ "$SETTINGS" = manual ]; then
        settings_manual_note
    fi
    true
}
settings_manual_note() {
    echo -e "${YELLOW}Note:${NC} $SETTINGS_FILE has no handoff hook (a symlink, not JSON, or no python3)."
    echo "Add the hook and the compaction threshold by hand: WORKFLOW.md, \"Handoff after compaction\"."
}

# A value of the project workflow.conf, without quotes.
conf_value() {
    [ -f "$CONF" ] || return 0
    sed -n "s/^$1=//p" "$CONF" | tail -1 | sed -e "s/^['\"]//" -e "s/['\"]\$//"
}

# ask <prompt> <default>: the answer goes to REPLY_VAL; with --yes the default.
ask() {
    REPLY_VAL=""
    if [ "$ASSUME_YES" = true ]; then
        REPLY_VAL="$2"
        echo "$1$2"
        return 0
    fi
    read -r -p "$1" REPLY_VAL <"$TTY" || true
    REPLY_VAL=${REPLY_VAL:-$2}
}

# check_value <variable> <value> <allowed>...: stop on a value outside the list.
check_value() {
    local var="$1" value="$2" allowed
    shift 2
    for allowed in "$@"; do
        [ "$value" = "$allowed" ] && return 0
    done
    die "$var must be one of: $* (got: '$value')"
}

# copy_missing <root> <path>: copy the files under <root>/<path> that the project
# does not have at <path>; existing files stay. An explicit check instead of "cp -n":
# its behavior differs between cp versions. -L also keeps a broken symlink, which -e
# reports as missing. The copied paths go to COPIED.
COPIED=()
copy_missing() {
    local root="$1" src dst
    [ -e "$root/$2" ] || return 0
    while IFS= read -r -d '' src; do
        dst=${src#"$root/"}
        if [ -e "$dst" ] || [ -L "$dst" ]; then continue; fi
        mkdir -p "$(dirname "$dst")"
        cp "$src" "$dst"
        COPIED+=("$dst")
    done < <(find "$root/$2" -type f -print0)
}
# copy_docs: the missing files of DOCS_SRC (prepare_docs).
copy_docs() {
    local entry
    for entry in "$DOCS_SRC"/* "$DOCS_SRC"/.[!.]*; do
        [ -e "$entry" ] && copy_missing "$DOCS_SRC" "$(basename "$entry")"
    done
    true
}

# --- The place of ADRs and the product file ---

# The configuration of a documentation site generator in the project, empty if none:
# files in docs/ of such a project may go on the site. A docs/ folder alone is not a
# site.
find_docs_site() {
    local f
    for f in mkdocs.yml mkdocs.yaml zensical.toml \
        docusaurus.config.js docusaurus.config.ts docusaurus.config.mjs docusaurus.config.cjs \
        book.toml docs/conf.py docs/source/conf.py .vitepress docs/.vitepress \
        hugo.toml hugo.yaml hugo.json _config.yml docs/_config.yml \
        antora-playbook.yml .readthedocs.yaml .readthedocs.yml; do
        if [ -e "$f" ]; then
            echo "$f"
            return 0
        fi
    done
}

# path_within <path> <place>: the path is the place or lies inside it.
path_within() {
    case "$1" in "$2"|"$2"/*) return 0 ;; esac
    return 1
}

# check_rel_path <variable> <path>: a path relative to the project root that stays
# inside the project and away from .git and the workflow files; the error names the
# variable.
check_rel_path() {
    local var="$1" p="$2" part parts dir root real
    [ -n "$p" ] || die "$var is empty; nothing is changed."
    case "$p" in
        /*) die "$var must be a path relative to the project root (got: '$p'); nothing is changed." ;;
    esac
    [[ "$p" =~ ^[A-Za-z0-9._/-]+$ ]] \
        || die "$var may hold only letters, digits and . _ / - (got: '$p'); nothing is changed."
    IFS=/ read -ra parts <<< "$p"
    for part in "${parts[@]}"; do
        case "$part" in
            ""|.|..) die "$var must not hold empty, . or .. parts (got: '$p'); nothing is changed." ;;
            # dirname, cp and mkdir read such a part as an option.
            -*) die "$var must not hold parts that start with - (got: '$p'); nothing is changed." ;;
        esac
    done
    case "$p" in
        */) die "$var must not end with / (got: '$p'); nothing is changed." ;;
        .context) die "$var must not be .context itself (got: '$p'); nothing is changed." ;;
    esac
    # .context/ may hold them, but not its workflow places: those of template/.context/
    # and the generated status.md.
    local own
    for own in .git .claude CLAUDE.md WORKFLOW.md .context/tasks .context/notes \
        .context/history .context/discussions .context/blueprint.md .context/status.md; do
        path_within "$p" "$own" \
            && die "$var must not point into $own, a place of git or the workflow (got: '$p'); nothing is changed."
    done
    # An existing file on the way blocks the folders under it.
    dir=$(dirname "$p")
    while [ "$dir" != . ]; do
        { [ -e "$dir" ] || [ -L "$dir" ]; } && [ ! -d "$dir" ] \
            && die "$var leads through the file $dir (got: '$p'); nothing is changed."
        dir=$(dirname "$dir")
    done
    # A symlink on the way may lead out of the project: resolve the nearest existing
    # folder.
    dir="$p"
    while [ "$dir" != . ] && [ ! -d "$dir" ]; do dir=$(dirname "$dir"); done
    root=$(pwd -P)
    real=$(cd "$dir" && pwd -P)
    case "$real" in
        "$root"|"$root"/*) ;;
        *) die "$var leads outside the project (got: '$p'); nothing is changed." ;;
    esac
}

# default_docs_paths: fill an empty DECISIONS_DIR and PRODUCT_FILE with the defaults
# of the profile.
default_docs_paths() {
    case "$PROFILE" in
        contribution) DECISIONS_DIR=${DECISIONS_DIR:-none}; PRODUCT_FILE=${PRODUCT_FILE:-none} ;;
        # Own-oss: public ADRs live in the code repository.
        own-oss) DECISIONS_DIR=${DECISIONS_DIR:-code/docs/decisions} ;;
    esac
    DECISIONS_DIR=${DECISIONS_DIR:-docs/decisions}
    PRODUCT_FILE=${PRODUCT_FILE:-docs/product.md}
}

# DECISIONS_DIR and PRODUCT_FILE, before any change. The value of the project
# workflow.conf stays (take-over); a missing value comes from WT_DECISIONS_DIR and
# WT_PRODUCT_FILE. Without them, a project with a documentation site gets a question,
# with --yes an error; other projects get docs/decisions and docs/product.md.
settle_docs_paths() {
    if [ "$PROFILE" = "contribution" ]; then
        DECISIONS_DIR=none
        PRODUCT_FILE=none
        return 0
    fi
    local dec_var=WT_DECISIONS_DIR prod_var=WT_PRODUCT_FILE site
    DECISIONS_DIR=""
    PRODUCT_FILE=""
    if [ "$TAKE_OVER" = true ]; then
        DECISIONS_DIR=$(conf_value DECISIONS_DIR)
        PRODUCT_FILE=$(conf_value PRODUCT_FILE)
        [ -n "$DECISIONS_DIR" ] && dec_var="DECISIONS_DIR of $CONF"
        [ -n "$PRODUCT_FILE" ] && prod_var="PRODUCT_FILE of $CONF"
    fi
    [ "$PROFILE" = "own-oss" ] && [ -z "$DECISIONS_DIR" ] && DECISIONS_DIR=code/docs/decisions
    DECISIONS_DIR=${DECISIONS_DIR:-${WT_DECISIONS_DIR:-}}
    PRODUCT_FILE=${PRODUCT_FILE:-${WT_PRODUCT_FILE:-}}
    if { [ -z "$DECISIONS_DIR" ] || [ -z "$PRODUCT_FILE" ]; } && site=$(find_docs_site) && [ -n "$site" ]; then
        if [ "$ASSUME_YES" = true ]; then
            die "the project has a documentation site ($site), and ADRs and the product file in docs/ may go on it. Set WT_DECISIONS_DIR and WT_PRODUCT_FILE (docs/decisions and docs/product.md keep the defaults); nothing is changed."
        fi
        echo "The project has a documentation site ($site): ADRs and the product file in docs/ may go on it."
        if [ -z "$DECISIONS_DIR" ]; then
            ask "Folder of ADRs (default: docs/decisions): " docs/decisions
            DECISIONS_DIR="$REPLY_VAL"
        fi
        if [ -z "$PRODUCT_FILE" ]; then
            ask "Product file (default: docs/product.md): " docs/product.md
            PRODUCT_FILE="$REPLY_VAL"
        fi
    fi
    default_docs_paths
    DECISIONS_DIR=${DECISIONS_DIR%/}
    # Own-oss: the ADRs live in the code repository (code/ may be a symlink), and the
    # installer copies nothing there.
    if [ "$DECISIONS_DIR" != none ] && [ "$PROFILE" != own-oss ]; then
        check_rel_path "$dec_var" "$DECISIONS_DIR"
        { [ -e "$DECISIONS_DIR" ] || [ -L "$DECISIONS_DIR" ]; } && [ ! -d "$DECISIONS_DIR" ] \
            && die "$dec_var is a file, not a folder (got: '$DECISIONS_DIR'); nothing is changed."
    fi
    if [ "$PRODUCT_FILE" != none ]; then
        check_rel_path "$prod_var" "$PRODUCT_FILE"
        [ -d "$PRODUCT_FILE" ] \
            && die "$prod_var is a folder, not a file (got: '$PRODUCT_FILE'); nothing is changed."
    fi
    [ "$PRODUCT_FILE" = none ] || case "$PRODUCT_FILE" in
        "$DECISIONS_DIR"|"$DECISIONS_DIR"/*) die "$prod_var must not lie inside the folder of ADRs ($DECISIONS_DIR); nothing is changed." ;;
    esac
    case "$DECISIONS_DIR" in
        "$PRODUCT_FILE"/*) die "$dec_var must not lie under the product file ($PRODUCT_FILE); nothing is changed." ;;
    esac
    true
}

# Keys of the template workflow.conf that the project workflow.conf lacks, with their
# comments, into $CONF_ADD; their names into CONF_KEYS. The default of each key is
# the value of the prepared template. Keys of SETTLED_KEYS take it without a question.
SETTLED_KEYS=""
plan_conf_additions() {
    local key line comment
    CONF_ADD="$TMPDIR_WT/conf.add"
    CONF_KEYS=()
    : > "$CONF_ADD"
    # The loop reads from fd 3: stdin stays free for the answers.
    while IFS= read -r key <&3; do
        grep -q "^$key=" "$CONF" 2>/dev/null && continue
        line=$(grep -m1 "^$key=" "$TEMPLATE_CONF")
        if [[ "$SETTLED_KEYS" == *" $key "* ]]; then
            # Already answered: the prepared template holds the value.
            REPLY_VAL="${line#*=}"
        else
            ask "New setting $key (default: ${line#*=}): " "${line#*=}"
        fi
        # workflow.conf is sourced by bash: quote a typed value, keep the default as is.
        if [ "$REPLY_VAL" != "${line#*=}" ]; then
            REPLY_VAL="'${REPLY_VAL//\'/\'\\\'\'}'"
        fi
        comment=$(awk -v key="$key" '/^#/ { buf = buf $0 "\n"; next }
            index($0, key "=") == 1 { printf "%s", buf; exit } { buf = "" }' "$TEMPLATE_CONF")
        { echo ""; [ -n "$comment" ] && printf '%s\n' "$comment"; echo "$key=$REPLY_VAL"; } >> "$CONF_ADD"
        CONF_KEYS+=("$key")
    done 3< <(sed -n 's/^\([A-Z_][A-Z0-9_]*\)=.*/\1/p' "$TEMPLATE_CONF")
}

# The new .gitignore into $GI_NEW: the template block is rebuilt in place and stays
# one block. GI_CHANGED – whether it differs from the current one.
plan_gitignore() {
    local gi_before="$TMPDIR_WT/gi.before" gi_after="$TMPDIR_WT/gi.after"
    GI_NEW="$TMPDIR_WT/gitignore"
    : > "$gi_before"; : > "$gi_after"
    if [ -f .gitignore ] && grep -qx '# workflow-template:start' .gitignore; then
        awk -v b="$gi_before" -v a="$gi_after" '
            /^# workflow-template:start$/ { inside = 1; seen = 1; next }
            inside { if (/^# workflow-template:end$/) inside = 0; next }
            { print > (seen ? a : b) }' .gitignore
        { cat "$gi_before"; gitignore_block "$(cat "$gi_before" "$gi_after")"; cat "$gi_after"; } > "$GI_NEW"
    elif [ -s .gitignore ]; then
        { cat .gitignore; echo ""; gitignore_block "$(cat .gitignore)"; } > "$GI_NEW"
    else
        gitignore_block "" > "$GI_NEW"
    fi
    GI_CHANGED=false
    cmp -s "$GI_NEW" .gitignore || GI_CHANGED=true
}

# Git of an update or a take-over: a clean tree, so the commit holds only the
# workflow. Sets COMMIT and BRANCH: workflow files hidden from git
# (.git/info/exclude) get no branch and no commit; devmeta context repositories keep
# a single branch and commit there.
plan_git() {
    if [ -n "$(git status --porcelain)" ]; then
        die "the working tree has changes. Commit or stash them, then run install.sh again."
    fi
    COMMIT=true
    BRANCH=""
    if git check-ignore -q "$CONF"; then
        COMMIT=false
    elif [ "$PROFILE" = "project" ]; then
        BRANCH="feature/workflow-update-$(date +%Y-%m-%d)"
    fi
}
branch_free() {
    if [ -n "$BRANCH" ] && git show-ref --verify --quiet "refs/heads/$BRANCH"; then
        die "branch $BRANCH already exists. Merge or delete it, then run install.sh again."
    fi
}
# The base of the update branch is the integration branch (.claude/rules/branching.md),
# not the current branch: the commits of a task branch stay out of the update, and the
# old workflow is read as the integration branch has it. Checks out the base detached;
# cleanup returns to PREV_REF until the update branch exists.
goto_base() {
    PREV_REF=$(git branch --show-current)
    [ -n "$PREV_REF" ] || PREV_REF=$(git rev-parse -q --verify HEAD || true)
    BASE_NAME="$PREV_REF"
    [ -n "$BRANCH" ] || return 0
    # A repeated run on the update branch goes on with it.
    [ "$PREV_REF" = "$BRANCH" ] && return 0
    git rev-parse -q --verify HEAD >/dev/null || return 0
    # Candidates in order: dev before main in the dev model; origin/<branch> before
    # the local branch with MERGE_MODE=pr and origin.
    local branches=(main) prefixes=(refs/heads/ refs/remotes/origin/) b p sha=""
    [ "$BRANCH_MODEL" = "dev" ] && branches=(dev main)
    if [ "$MERGE_MODE" = "pr" ] && git remote get-url origin >/dev/null 2>&1; then
        if git fetch -q origin; then
            prefixes=(refs/remotes/origin/ refs/heads/)
        else
            echo -e "${YELLOW}Warning:${NC} git fetch origin failed: the base is the local branch."
        fi
    fi
    for b in "${branches[@]}"; do
        for p in "${prefixes[@]}"; do
            sha=$(git rev-parse -q --verify "$p$b^{commit}") && break 2
        done
    done
    if [ -z "$sha" ]; then
        echo -e "${YELLOW}Warning:${NC} no branch main here or in origin: the update branch starts from $PREV_REF."
        return 0
    fi
    BASE_NAME=$b
    [ "$p" = refs/remotes/origin/ ] && BASE_NAME="origin/$b"
    if [ "$sha" != "$(git rev-parse HEAD)" ]; then
        echo "The update branch starts from $BASE_NAME; $PREV_REF is not changed."
        # Git overwrites ignored files without a question, and the way back deletes
        # them: an ignored file the base tracks would be lost.
        local clash
        clash=$(LC_ALL=C comm -12 \
            <(git ls-files -o -i --exclude-standard | LC_ALL=C sort) \
            <(git ls-tree -r --name-only "$sha" | LC_ALL=C sort))
        [ -z "$clash" ] || die "$BASE_NAME tracks files that are ignored here: $(echo $clash). Move them away, then run install.sh again; nothing is changed."
        git checkout -q --detach "$sha"
        SWITCHED=true
    fi
}
start_changes() {
    UPDATE_STARTED=true
    if [ -n "$BRANCH" ]; then
        git checkout -q -b "$BRANCH"
        UPDATE_BRANCH="$BRANCH"
    fi
}
# list <title> <item>...: print the title and the items, nothing without items.
list() { [ $# -gt 1 ] && { echo "$1"; shift; printf '  %s\n' "$@"; }; true; }
commit_report() {
    if [ "$COMMIT" = false ]; then
        echo "The workflow files are hidden from git: nothing is committed."
    elif [ -n "$BRANCH" ]; then
        echo "Committed on $BRANCH (from $BASE_NAME). Review it, then merge it as any task branch."
        if [ -n "$PREV_REF" ] && [ "$PREV_REF" != "$BASE_NAME" ] && [ "$PREV_REF" != "$BRANCH" ]; then
            echo "Your branch $PREV_REF is not changed."
        fi
    else
        echo "Committed on $PREV_REF."
    fi
}

# --- Update: bring a project with the manifest to the current template ---
update_workflow() {
    echo -e "${BLUE}workflow-template – updating the workflow of this project${NC}"
    echo ""

    # These keys choose the base, so they come from the current branch; the rest is
    # read on the base.
    PROFILE=$(manifest_answer PROFILE)
    PROFILE=${PROFILE:-project}
    BRANCH_MODEL=$(conf_value BRANCH_MODEL)
    MERGE_MODE=$(conf_value MERGE_MODE)
    BRANCH_MODEL=${BRANCH_MODEL:-trunk}
    MERGE_MODE=${MERGE_MODE:-local}

    plan_git
    goto_base
    [ -f "$MANIFEST" ] || die "$BASE_NAME has no install manifest ($MANIFEST): merge the installation into it first; nothing is changed."
    PROJECT_NAME=$(manifest_answer PROJECT_NAME)
    COMM_LANG=$(manifest_answer COMM_LANG)
    CONTEXT_LANG=$(manifest_answer CONTEXT_LANG)
    CODE_LANG=$(manifest_answer CODE_LANG)
    CODE_REPO=$(conf_value CODE_REPO)
    UPSTREAM_REPO=$(conf_value UPSTREAM_REPO)
    UPSTREAM_BRANCH=$(conf_value UPSTREAM_BRANCH)
    # The update does not touch docs/: the values only fill the template workflow.conf.
    DECISIONS_DIR=$(conf_value DECISIONS_DIR)
    PRODUCT_FILE=$(conf_value PRODUCT_FILE)
    default_docs_paths

    fetch_template
    prepare_template

    # Plan the file actions. Questions come before any change.
    local copies=() deletes=() replaced=() added=() removed=() kept=() blocked=()
    local lines="" path new_h old_h cur_h
    echo ""
    # The loops read from fd 3: stdin stays free for the answers.
    while IFS= read -r path <&3; do
        new_h=""; cur_h=""
        [ -f "$TEMPLATE_DIR/$path" ] && new_h=$(file_hash "$TEMPLATE_DIR/$path")
        old_h=$(manifest_hash "$path")
        if [ -e "$path" ]; then cur_h=$(file_hash "$path"); elif [ -L "$path" ]; then cur_h=broken-link; fi
        if [ -z "$new_h" ]; then
            # The new template removed the file.
            if [ -z "$cur_h" ]; then
                :
            elif [ "$cur_h" = "$old_h" ]; then
                deletes+=("$path"); removed+=("$path")
            else
                ask "$path is removed from the template, but you changed it. [k]eep yours / [d]elete (default: keep): " keep
                if [[ "$REPLY_VAL" == d* || "$REPLY_VAL" == D* ]]; then
                    deletes+=("$path"); removed+=("$path")
                else
                    kept+=("$path (removed from the template, now a project file)")
                fi
            fi
            continue
        fi
        if [ -z "$old_h" ]; then
            # A new template file.
            if [ -z "$cur_h" ]; then
                copies+=("$path"); added+=("$path")
            elif [ "$cur_h" != "$new_h" ]; then
                blocked+=("$path")
                continue
            fi
        elif [ "$cur_h" = "$old_h" ]; then
            if [ "$new_h" != "$old_h" ]; then
                copies+=("$path"); replaced+=("$path")
            fi
        elif [ "$cur_h" != "$new_h" ]; then
            # Changed or deleted in the project after the installation.
            if [ "$new_h" = "$old_h" ]; then
                kept+=("$path")
            else
                ask "$path: you changed it and the template has a new version. [k]eep yours / [t]ake new (default: keep): " keep
                if [[ "$REPLY_VAL" == t* || "$REPLY_VAL" == T* ]]; then
                    copies+=("$path"); replaced+=("$path")
                else
                    kept+=("$path")
                fi
            fi
        fi
        lines+="file $new_h $path"$'\n'
    done 3< <({ owned_files "$TEMPLATE_DIR"; sed -n 's/^file [^ ]* //p' "$MANIFEST"; } | LC_ALL=C sort -u)
    plan_settings
    # Other files of the installer stay as they are; the settings file is planned.
    local others
    others=$(grep '^installer' "$MANIFEST" | grep -v " $SETTINGS_FILE\$" || true)
    [ -n "$others" ] && lines+="$others"$'\n'
    [ -n "$SETTINGS_LINES" ] && lines+="$SETTINGS_LINES"$'\n'
    write_manifest "$TMPDIR_WT/manifest" "${lines%$'\n'}"

    # workflow.conf: the project values stay; new keys of the template are added.
    plan_conf_additions
    plan_gitignore

    # CLAUDE.md belongs to the project: show what the template changed in it.
    local claude_changed=false
    if ! cmp -s "$TEMPLATE_DIR/CLAUDE.md" "$CLAUDE_BASE"; then
        claude_changed=true
        echo ""
        if [ -f "$CLAUDE_BASE" ]; then
            echo "The template CLAUDE.md changed. Carry what you need into your CLAUDE.md:"
            diff -u -L "CLAUDE.md (installed template)" -L "CLAUDE.md (new template)" \
                "$CLAUDE_BASE" "$TEMPLATE_DIR/CLAUDE.md" || true
        else
            echo "No copy of the installed template CLAUDE.md: compare your CLAUDE.md with the new template by hand."
        fi
    fi

    # A settings file that git ignores gives no commit: alone it is not an update.
    local settings_commit=false
    if [ "$SETTINGS" = changed ] && ! git check-ignore -q "$SETTINGS_FILE"; then
        settings_commit=true
    fi
    if [ ${#copies[@]} -eq 0 ] && [ ${#deletes[@]} -eq 0 ] && [ ! -s "$CONF_ADD" ] \
        && [ "$GI_CHANGED" = false ] && [ "$claude_changed" = false ] \
        && [ "$settings_commit" = false ] && cmp -s "$TMPDIR_WT/manifest" "$MANIFEST"; then
        apply_settings
        echo ""
        echo -e "${GREEN}Nothing to update.${NC} The workflow matches the template."
        list "Your changed template files (kept):" "${kept[@]}"
        settings_report
        return 0
    fi

    # Checked only now: a repeated run with nothing to update must not fail on the
    # branch of the previous run.
    branch_free

    # Apply. The manifest goes last: an interrupted update leaves the old one.
    start_changes
    for path in "${copies[@]}"; do
        mkdir -p "$(dirname "$path")"
        rm -f "$path"
        cp -a "$TEMPLATE_DIR/$path" "$path"
    done
    local dir
    for path in "${deletes[@]}"; do
        rm -f "$path"
        dir=$(dirname "$path")
        while [ "$dir" != "." ] && [ "$dir" != ".claude" ] && rmdir "$dir" 2>/dev/null; do
            dir=$(dirname "$dir")
        done
    done
    cat "$CONF_ADD" >> "$CONF"
    [ "$GI_CHANGED" = true ] && cp "$GI_NEW" .gitignore
    apply_settings
    mkdir -p "$MANIFEST_DIR"
    cp "$TEMPLATE_DIR/CLAUDE.md" "$CLAUDE_BASE"
    cp "$TMPDIR_WT/manifest" "$MANIFEST"

    if [ "$COMMIT" = true ]; then
        git add -A .
        git commit -q -m "chore: update workflow from template"
    fi
    UPDATE_STARTED=false

    echo ""
    echo -e "${GREEN}Done!${NC} The workflow is updated."
    list "Replaced:" "${replaced[@]}"
    list "Added:" "${added[@]}"
    list "Deleted:" "${removed[@]}"
    list "Your changed template files (kept):" "${kept[@]}"
    list "Not added – a project file has the same name:" "${blocked[@]}"
    list "New settings in $CONF:" "${CONF_KEYS[@]}"
    [ "$GI_CHANGED" = true ] && echo "The template block of .gitignore is updated."
    [ "$claude_changed" = true ] && echo "CLAUDE.md is not changed: see the template diff above."
    settings_report
    commit_report
}

# The paths of the arguments of --take-over, relative to the project, into OLD_RELS.
# Every path exists and lies inside the project; nothing is changed otherwise.
resolve_old_paths() {
    local root p abs dir rel
    root=$(pwd -P)
    OLD_RELS=()
    for p in "${OLD_PATHS[@]}"; do
        { [ -e "$p" ] || [ -L "$p" ]; } || die "$p: not found; nothing is changed."
        if [ -d "$p" ] && [ ! -L "$p" ]; then
            abs=$(cd "$p" && pwd -P)
        else
            dir=$(cd "$(dirname "$p")" && pwd -P)
            abs="$dir/$(basename "$p")"
        fi
        case "$abs" in
            "$root"/*) rel=${abs#"$root"/} ;;
            *) die "$p is outside the project; nothing is changed." ;;
        esac
        case "$rel" in
            .git|.git/*) die "$p is inside .git; nothing is changed." ;;
        esac
        case "$CONF" in
            "$rel"|"$rel"/*) die "$p holds $CONF: its values stay; nothing is changed." ;;
        esac
        OLD_RELS+=("$rel")
    done
}

# --- Take-over: bring a project with an older workflow without the manifest to the
# current template ---
take_over() {
    echo -e "${BLUE}workflow-template – taking over the older workflow of this project${NC}"
    echo ""

    # The project values stay; a key the project lacks comes from WT_*, else the
    # default; without --yes the installer asks for it. These keys shape the template,
    # the branch and the manifest, so they are settled here, before any of them.
    # PROFILE, BRANCH_MODEL and MERGE_MODE choose the base of the update branch, so
    # they come from the current branch; the rest is read on the base.
    PROFILE=$(conf_value PROFILE)
    if [ -z "$PROFILE" ]; then
        ask "Profile [project/own-oss/contribution] (default: ${WT_PROFILE:-project}): " "${WT_PROFILE:-project}"
        PROFILE="$REPLY_VAL"
    fi
    check_value PROFILE "$PROFILE" project own-oss contribution
    local default_branch=${WT_BRANCH_MODEL:-trunk} default_merge=${WT_MERGE_MODE:-local}
    if [ "$PROFILE" = "contribution" ]; then
        default_branch=trunk
        default_merge=pr
    fi
    BRANCH_MODEL=$(conf_value BRANCH_MODEL)
    if [ -z "$BRANCH_MODEL" ]; then
        ask "Branch model [trunk/dev] (default: $default_branch): " "$default_branch"
        BRANCH_MODEL="$REPLY_VAL"
    fi
    MERGE_MODE=$(conf_value MERGE_MODE)
    if [ -z "$MERGE_MODE" ]; then
        ask "Merge mode [local/pr] (default: $default_merge): " "$default_merge"
        MERGE_MODE="$REPLY_VAL"
    fi
    check_value BRANCH_MODEL "$BRANCH_MODEL" trunk dev
    check_value MERGE_MODE "$MERGE_MODE" local pr

    plan_git
    goto_base
    [ -f "$MANIFEST" ] && die "$BASE_NAME has the install manifest: update it without --take-over; nothing is changed."
    has_old_workflow || die "$BASE_NAME has no older workflow to take over: merge it there first; nothing is changed."
    branch_free
    resolve_old_paths

    CODE_REPO=$(conf_value CODE_REPO)
    UPSTREAM_REPO=$(conf_value UPSTREAM_REPO)
    UPSTREAM_BRANCH=$(conf_value UPSTREAM_BRANCH)
    if [ "$PROFILE" != "project" ] && [ -z "$CODE_REPO" ]; then
        ask "Clone URL of the code repository (default: ${WT_CODE_REPO:-none}): " "${WT_CODE_REPO:-}"
        CODE_REPO="$REPLY_VAL"
    fi
    if [ "$PROFILE" = "contribution" ]; then
        if [ -z "$UPSTREAM_REPO" ]; then
            ask "URL of the original (upstream) repository (default: ${WT_UPSTREAM_REPO:-none}): " "${WT_UPSTREAM_REPO:-}"
            UPSTREAM_REPO="$REPLY_VAL"
        fi
        if [ -z "$UPSTREAM_BRANCH" ]; then
            ask "Upstream default branch (default: ${WT_UPSTREAM_BRANCH:-main}): " "${WT_UPSTREAM_BRANCH:-main}"
            UPSTREAM_BRANCH="$REPLY_VAL"
        fi
        [ -n "$UPSTREAM_REPO" ] || die "the contribution profile needs the upstream repository: set WT_UPSTREAM_REPO."
    fi
    settle_docs_paths
    # An old path is deleted, and copy_docs brings back only the template index: the
    # ADRs and the product file of the project would be lost.
    local old place
    for old in "${OLD_RELS[@]}"; do
        for place in "$DECISIONS_DIR" "$PRODUCT_FILE"; do
            [ "$place" = none ] && continue
            path_within "$place" "$old" \
                && die "$old holds $place, the place of ADRs or the product file; nothing is changed."
            path_within "$old" "$place" \
                && die "$old lies inside $place, the place of ADRs or the product file; nothing is changed."
        done
    done

    ask "Project name (default: ${WT_NAME:-$(basename "$PWD")}): " "${WT_NAME:-$(basename "$PWD")}"
    PROJECT_NAME="$REPLY_VAL"
    ask "Communication language (default: ${WT_COMM_LANG:-English}): " "${WT_COMM_LANG:-English}"
    COMM_LANG="$REPLY_VAL"
    ask ".context/ files language (default: ${WT_CONTEXT_LANG:-English}): " "${WT_CONTEXT_LANG:-English}"
    CONTEXT_LANG="$REPLY_VAL"
    ask "Code comments language (default: ${WT_CODE_LANG:-English}): " "${WT_CODE_LANG:-English}"
    CODE_LANG="$REPLY_VAL"

    fetch_template
    prepare_template
    echo ""
    SETTLED_KEYS=" PROFILE BRANCH_MODEL MERGE_MODE CODE_DIR CODE_REPO UPSTREAM_REPO UPSTREAM_BRANCH DECISIONS_DIR PRODUCT_FILE "
    plan_conf_additions
    plan_gitignore

    local lines="" path replaced=() added=() removed=()
    while IFS= read -r path; do
        lines+="file $(file_hash "$TEMPLATE_DIR/$path") $path"$'\n'
    done < <(owned_files "$TEMPLATE_DIR")
    plan_settings "${OLD_RELS[@]}"
    [ -n "$SETTINGS_LINES" ] && lines+="$SETTINGS_LINES"
    write_manifest "$TMPDIR_WT/manifest" "${lines%$'\n'}"

    # Apply. The manifest goes last: an interrupted take-over leaves no manifest.
    UNDO_PATHS=".claude .context CLAUDE.md WORKFLOW.md"
    [ -d "$DOCS_SRC/docs" ] && UNDO_PATHS+=" docs"
    [ "$DECISIONS_DIR" != none ] && [ -e "$DOCS_SRC/$DECISIONS_DIR" ] && UNDO_PATHS+=" $DECISIONS_DIR"
    [ "$PRODUCT_FILE" != none ] && UNDO_PATHS+=" $PRODUCT_FILE"
    start_changes
    if [ "$COMMIT" = false ] && [ ${#OLD_RELS[@]} -gt 0 ]; then
        # Hidden from git: nothing restores a deleted file, so keep a copy.
        local backup="$MANIFEST_DIR/taken-over"
        UNDO_NOTE="The deleted old paths are copied to $backup/."
        for path in "${OLD_RELS[@]}"; do
            mkdir -p "$backup/$(dirname "$path")"
            cp -a "$path" "$backup/$path"
        done
    fi
    for path in "${OLD_RELS[@]}"; do
        rm -rf "$path"
        removed+=("$path")
    done
    while IFS= read -r path; do
        if [ -e "$path" ] || [ -L "$path" ]; then replaced+=("$path"); else added+=("$path"); fi
        mkdir -p "$(dirname "$path")"
        rm -rf "$path"
        cp -a "$TEMPLATE_DIR/$path" "$path"
    done < <(owned_files "$TEMPLATE_DIR")
    COPIED=()
    copy_missing "$TEMPLATE_DIR" .context
    copy_docs
    local claude_kept=true
    if [ ! -e CLAUDE.md ] && [ ! -L CLAUDE.md ]; then
        cp "$TEMPLATE_DIR/CLAUDE.md" CLAUDE.md
        COPIED+=(CLAUDE.md)
        claude_kept=false
    fi
    if [ ! -e "$CONF" ]; then
        # The header of the template: the comment lines before the first empty line.
        mkdir -p "$(dirname "$CONF")"
        sed '/^$/q' "$TEMPLATE_CONF" | sed '$ { /^$/d; }' > "$CONF"
    fi
    cat "$CONF_ADD" >> "$CONF"
    [ "$GI_CHANGED" = true ] && cp "$GI_NEW" .gitignore
    apply_settings
    mkdir -p "$MANIFEST_DIR"
    cp "$TEMPLATE_DIR/CLAUDE.md" "$CLAUDE_BASE"
    cp "$TMPDIR_WT/manifest" "$MANIFEST"

    # status.md is generated by /report and ignored by the template: an old workflow
    # may have committed it. It leaves the index and stays on disk.
    local untracked=()
    if [ "$COMMIT" = true ]; then
        if git ls-files --error-unmatch .context/status.md >/dev/null 2>&1; then
            git rm -q --cached .context/status.md
            untracked+=(.context/status.md)
        fi
        git add -A .
        git commit -q -m "chore: take over workflow from template"
    fi
    UPDATE_STARTED=false

    echo ""
    echo -e "${GREEN}Done!${NC} The workflow is taken over; from now on update it with"
    echo ".claude/scripts/workflow.sh update."
    list "Replaced by the template version:" "${replaced[@]}"
    list "Added:" "${added[@]}"
    list "Deleted (old paths of the arguments):" "${removed[@]}"
    list "Added – missing in the project:" "${COPIED[@]}"
    list "Removed from git, kept on disk:" "${untracked[@]}"
    list "New settings in $CONF:" "${CONF_KEYS[@]}"
    [ "$GI_CHANGED" = true ] && echo "The template block of .gitignore is updated."
    [ -n "$UNDO_NOTE" ] && echo "$UNDO_NOTE"
    settings_report
    if [ "$claude_kept" = true ]; then
        echo "CLAUDE.md is kept. The template CLAUDE.md with your values: $CLAUDE_BASE."
        echo "Carry what you need into CLAUDE.md."
    fi
    commit_report
}

# Choose the action by the state of the project.
if [ -f "$MANIFEST" ]; then
    if [ "$TAKE_OVER" = true ]; then
        die "this project has the install manifest: update it without --take-over; nothing is changed."
    fi
    update_workflow
    exit 0
fi
if has_old_workflow; then
    if [ "$TAKE_OVER" = true ]; then
        take_over
        exit 0
    fi
    echo -e "${RED}Error:${NC} this project has a workflow without the install manifest ($MANIFEST)."
    echo "It was installed by an older install.sh or by hand. Take it over with"
    echo "install.sh --take-over (SETUP.md); nothing is changed."
    exit 1
fi
if [ "$TAKE_OVER" = true ]; then
    die "no older workflow to take over: no $CONF, .claude/skills/meta or .claude/index.md."
fi

# The answers from the WT_* variables (SETUP.md); every value is checked before any
# change.
env_answers() {
    PROFILE=${WT_PROFILE:-project}
    check_value WT_PROFILE "$PROFILE" project own-oss contribution
    PROJECT_NAME=${WT_NAME:-$(basename "$PWD")}
    REMOTE_URL=${WT_REMOTE:-}
    CODE_REPO=${WT_CODE_REPO:-}
    UPSTREAM_REPO=${WT_UPSTREAM_REPO:-}
    UPSTREAM_BRANCH=${WT_UPSTREAM_BRANCH:-main}
    if [ "$PROFILE" = "contribution" ] && [ -z "$UPSTREAM_REPO" ]; then
        die "the contribution profile needs the upstream repository: set WT_UPSTREAM_REPO."
    fi
    COMM_LANG=${WT_COMM_LANG:-English}
    CONTEXT_LANG=${WT_CONTEXT_LANG:-English}
    CODE_LANG=${WT_CODE_LANG:-English}
    HIDE_FILES=${WT_HIDE_FILES:-n}
    HIDE_COMMITS=${WT_HIDE_COMMITS:-n}
    DO_COMMIT=${WT_COMMIT:-n}
    check_value WT_HIDE_FILES "$HIDE_FILES" y n Y N
    check_value WT_HIDE_COMMITS "$HIDE_COMMITS" y n Y N
    check_value WT_COMMIT "$DO_COMMIT" y n Y N
    # Hiding files applies to the project profile only, as in the questions.
    [ "$PROFILE" = "project" ] || HIDE_FILES=n
    BRANCH_MODEL=${WT_BRANCH_MODEL:-trunk}
    MERGE_MODE=${WT_MERGE_MODE:-local}
    check_value WT_BRANCH_MODEL "$BRANCH_MODEL" trunk dev
    check_value WT_MERGE_MODE "$MERGE_MODE" local pr
    if [ "$PROFILE" = "contribution" ]; then
        BRANCH_MODEL=trunk
        MERGE_MODE=pr
    fi
    settle_docs_paths
}

# The answers from the questions, in the order of the profile.
ask_answers() {
    # Collect data
    echo "Profile:"
    echo "  project      – code and workflow context in this repository"
    echo "  own-oss      – this is a private devmeta repository; your public code repository"
    echo "                 is cloned into code/ and receives no workflow files"
    echo "  contribution – private devmeta repository for a contribution to someone else's"
    echo "                 project; your fork is cloned into code/"
    read -p "Profile [project/own-oss/contribution] (default: project): " PROFILE <"$TTY"
    PROFILE=${PROFILE:-project}
    case "$PROFILE" in
        project|own-oss|contribution) ;;
        *) echo -e "${RED}Error:${NC} unknown profile: $PROFILE"; exit 1 ;;
    esac

    read -p "Project name: " PROJECT_NAME <"$TTY"
    if [ -z "$PROJECT_NAME" ]; then
        echo -e "${RED}Error:${NC} project name cannot be empty."
        exit 1
    fi

    if [ "$PROFILE" = "project" ]; then
        read -p "Remote URL (Enter – configure later): " REMOTE_URL <"$TTY"
    else
        read -p "Remote URL of this private devmeta repository (Enter – configure later): " REMOTE_URL <"$TTY"
        if [ "$PROFILE" = "own-oss" ]; then
            read -p "Clone URL of your public code repository (Enter – clone into code/ later): " CODE_REPO <"$TTY"
        else
            read -p "Clone URL of your fork (Enter – clone into code/ later): " CODE_REPO <"$TTY"
            read -p "URL of the original (upstream) repository: " UPSTREAM_REPO <"$TTY"
            if [ -z "$UPSTREAM_REPO" ]; then
                echo -e "${RED}Error:${NC} the contribution profile needs the upstream repository."
                exit 1
            fi
            read -p "Upstream default branch (default: main): " UPSTREAM_BRANCH <"$TTY"
            UPSTREAM_BRANCH=${UPSTREAM_BRANCH:-main}
        fi
    fi

    # --- Language ---
    echo ""
    read -p "One language for everything (English), or configure per area? [one/multi]: " LANG_MODE <"$TTY"

    if [[ "$LANG_MODE" == "multi" ]]; then
        echo "  (Workflow docs are always in English)"
        read -p "  Communication language (ru/en/...): " COMM_LANG <"$TTY"
        read -p "  .context/ files language (ru/en/...): " CONTEXT_LANG <"$TTY"
        read -p "  Code comments language (ru/en/...): " CODE_LANG <"$TTY"
    else
        COMM_LANG="English"
        CONTEXT_LANG="English"
        CODE_LANG="English"
    fi

    echo ""
    if [ "$PROFILE" = "project" ]; then
        read -p "Hide assistant files from repository? (CLAUDE.md, WORKFLOW.md, .claude/, .context/ → .git/info/exclude) [y/N]: " HIDE_FILES <"$TTY"
    fi
    read -p "Hide assistant from commit messages? [y/N]: " HIDE_COMMITS <"$TTY"

    echo ""
    DO_COMMIT="n"
    read -p "Create initial commit? [y/N]: " DO_COMMIT <"$TTY"

    # --- Branches ---
    if [ "$PROFILE" = "contribution" ]; then
        # Someone else's project: task branches from upstream, every task ends in a PR.
        BRANCH_MODEL=trunk
        MERGE_MODE=pr
    else
        echo ""
        echo "Branch model:"
        echo "  trunk – main + feature/* (simplest; good for working alone with the agent)"
        echo "  dev   – main + dev + feature/* + hotfix/* (releases: dev → main manually)"
        read -p "Branch model [trunk/dev] (default: trunk): " BRANCH_MODEL <"$TTY"
        BRANCH_MODEL=${BRANCH_MODEL:-trunk}
        if [[ "$BRANCH_MODEL" != "trunk" && "$BRANCH_MODEL" != "dev" ]]; then
            echo -e "${RED}Error:${NC} branch model must be trunk or dev."
            exit 1
        fi
        echo "Merge mode:"
        echo "  local – /close merges the task branch on this machine (ff-only, no push)"
        echo "  pr    – /close pushes the task branch and opens a pull request (team work)"
        read -p "Merge mode [local/pr] (default: local): " MERGE_MODE <"$TTY"
        MERGE_MODE=${MERGE_MODE:-local}
        if [[ "$MERGE_MODE" != "local" && "$MERGE_MODE" != "pr" ]]; then
            echo -e "${RED}Error:${NC} merge mode must be local or pr."
            exit 1
        fi
    fi

    echo ""
    settle_docs_paths

    echo ""
    echo "  Profile:        $PROFILE"
    echo "  Project:        $PROJECT_NAME"
    [ -n "${CODE_REPO:-}" ] && echo "  Code repo:      $CODE_REPO → code/"
    [ -n "${UPSTREAM_REPO:-}" ] && echo "  Upstream:       $UPSTREAM_REPO ($UPSTREAM_BRANCH)"
    [ -n "$REMOTE_URL" ] && echo "  Remote:         $REMOTE_URL"
    echo "  Communication:  $COMM_LANG"
    echo "  Context files:  $CONTEXT_LANG"
    echo "  Code comments:  $CODE_LANG"
    echo "  Workflow docs:  English"
    [ "$DECISIONS_DIR" != none ] && echo "  ADRs:           $DECISIONS_DIR"
    [ "$PRODUCT_FILE" != none ] && echo "  Product file:   $PRODUCT_FILE"
    if [ "$PROFILE" != "project" ]; then
        echo "  Assistant: in this private devmeta repository"
    elif [[ "$HIDE_FILES" == "y" || "$HIDE_FILES" == "Y" ]]; then
        echo "  Assistant: hidden (exclude)"
    else
        echo "  Assistant: visible in repo"
    fi
    if [[ "$HIDE_COMMITS" == "y" || "$HIDE_COMMITS" == "Y" ]]; then
        echo "  Commits:   no attribution"
    else
        echo "  Commits:   with attribution"
    fi
    if [[ "$DO_COMMIT" == "y" || "$DO_COMMIT" == "Y" ]]; then
        echo "  Commit:    create"
    else
        echo "  Commit:    skip"
    fi
    echo "  Branches:  $BRANCH_MODEL model, $MERGE_MODE merge"
    echo ""
    read -p "Continue? [y/N]: " CONFIRM <"$TTY"
    if [[ "$CONFIRM" != "y" && "$CONFIRM" != "Y" ]]; then
        echo "Cancelled."
        exit 0
    fi
}

if [ "$ASSUME_YES" = true ]; then
    env_answers
else
    # Check: directory is not empty
    NON_GIT=$(find . -mindepth 1 -maxdepth 1 -not -name ".git" | wc -l)
    if [ "$NON_GIT" -gt 0 ]; then
        echo -e "${YELLOW}Warning:${NC} directory is not empty."
        echo "  Will be overwritten: WORKFLOW.md and the template files in .claude/"
        echo "  Kept if they exist: CLAUDE.md, files in .context/ and docs/"
        echo "  .claude/settings.json is kept; the handoff hook is added to it."
        echo "  .gitignore will be appended (not overwritten)."
        echo ""
        read -p "Continue? [y/N]: " OVERWRITE_CONFIRM <"$TTY"
        if [[ "$OVERWRITE_CONFIRM" != "y" && "$OVERWRITE_CONFIRM" != "Y" ]]; then
            echo "Cancelled."
            exit 0
        fi
        echo ""
    fi
    echo -e "${BLUE}workflow-template – initializing new project${NC}"
    echo ""
    ask_answers
fi

echo ""
if [ "$GIT_INIT" = true ]; then
    echo "No git repository here: git init"
    # The workflow expects main; "git init -b" needs git 2.28, symbolic-ref works on any.
    git init -q
    git symbolic-ref HEAD refs/heads/main
fi

# Save existing .gitignore
EXISTING_GITIGNORE=""
[ -f ".gitignore" ] && EXISTING_GITIGNORE=$(cat .gitignore)

fetch_template
prepare_template

# A skill of the project with the name of a template skill is an older workflow too:
# a new installation would replace it without asking.
for skill in "$TEMPLATE_DIR"/.claude/skills/*/; do
    name=$(basename "$skill")
    if [ -e ".claude/skills/$name" ]; then
        echo -e "${RED}Error:${NC} .claude/skills/$name has the name of a template skill: this"
        echo "project has an older workflow without the install manifest ($MANIFEST)."
        echo "Take it over with install.sh --take-over (SETUP.md); nothing is changed."
        exit 1
    fi
done

# Workflow files are replaced. The project's CLAUDE.md, its files in .context/, the
# ADR folder and the product file are never overwritten: only the missing ones are
# added.
# docs/ of the template is in DOCS_SRC already (prepare_docs).
for item in "$TEMPLATE_DIR"/* "$TEMPLATE_DIR"/.[!.]*; do
    [ -e "$item" ] || continue
    case "$(basename "$item")" in
        .context|CLAUDE.md) continue ;;
    esac
    cp -a "$item" .
done
copy_missing "$TEMPLATE_DIR" .context
copy_docs
CLAUDE_KEPT=false
if [ -e CLAUDE.md ] || [ -L CLAUDE.md ]; then
    CLAUDE_KEPT=true
else
    cp "$TEMPLATE_DIR/CLAUDE.md" CLAUDE.md
fi

# Process .gitignore: append the template lines inside markers, so uninstall.sh can
# remove exactly them
{
    [ -n "$EXISTING_GITIGNORE" ] && { echo "$EXISTING_GITIGNORE"; echo ""; }
    gitignore_block "$EXISTING_GITIGNORE"
} > .gitignore.new
mv .gitignore.new .gitignore

# Hide assistant files via .git/info/exclude
if [[ "$HIDE_FILES" == "y" || "$HIDE_FILES" == "Y" ]]; then
    EXCLUDE_FILE=$(git rev-parse --git-path info/exclude)
    mkdir -p "$(dirname "$EXCLUDE_FILE")"
    {
        echo ""
        echo "# workflow-template:start"
        echo "CLAUDE.md"
        echo "WORKFLOW.md"
        echo ".claude/"
        echo ".context/"
        echo "# workflow-template:end"
    } >> "$EXCLUDE_FILE"
fi

# .claude/settings.json: the hook and the threshold (plan_settings), with attribution
# hidden in a new file if asked. Without python3 a new file gets only the
# attribution, as before the hook.
HIDE_ARG=()
[[ "$HIDE_COMMITS" == "y" || "$HIDE_COMMITS" == "Y" ]] && HIDE_ARG=(--hide-commits)
HAD_SETTINGS=false
{ [ -e "$SETTINGS_FILE" ] || [ -L "$SETTINGS_FILE" ]; } && HAD_SETTINGS=true
plan_settings "${HIDE_ARG[@]}"
apply_settings
if [ "$SETTINGS" = manual ] && [ "$HAD_SETTINGS" = false ] && [ ${#HIDE_ARG[@]} -gt 0 ]; then
    mkdir -p .claude
    echo '{
  "attribution": { "commit": "", "pr": "" }
}' > "$SETTINGS_FILE"
    SETTINGS_LINES="installer $(file_hash "$SETTINGS_FILE") $SETTINGS_FILE"
fi

# Write the manifest: the files the template owns, their hashes, and the file the
# installer itself created. Before the initial commit, so the commit holds it.
MANIFEST_LINES=""
while IFS= read -r path; do
    MANIFEST_LINES+="file $(file_hash "$TEMPLATE_DIR/$path") $path"$'\n'
done < <(owned_files "$TEMPLATE_DIR")
[ -n "$SETTINGS_LINES" ] && MANIFEST_LINES+="$SETTINGS_LINES"$'\n'
mkdir -p "$MANIFEST_DIR"
write_manifest "$MANIFEST" "${MANIFEST_LINES%$'\n'}"
cp "$TEMPLATE_DIR/CLAUDE.md" "$CLAUDE_BASE"

# Set remote
if [ -n "$REMOTE_URL" ]; then
    if git remote get-url origin &>/dev/null 2>&1; then
        git remote set-url origin "$REMOTE_URL"
    else
        git remote add origin "$REMOTE_URL"
    fi
fi

# Initial commit
if [[ "$DO_COMMIT" == "y" || "$DO_COMMIT" == "Y" ]]; then
    echo "Creating initial commit..."
    git add .
    git commit -m "chore: init from workflow-template"
fi

# Devmeta profiles: clone the code repository and install the leak guard
if [ "$PROFILE" != "project" ]; then
    if [ -n "${CODE_REPO:-}" ]; then
        bash .claude/scripts/workflow.sh bootstrap || \
            echo -e "${YELLOW}Note:${NC} bootstrap failed – fix the URL in .claude/workflow.conf and run .claude/scripts/workflow.sh bootstrap"
    else
        echo -e "${YELLOW}Note:${NC} set CODE_REPO in .claude/workflow.conf, then run .claude/scripts/workflow.sh bootstrap"
    fi
fi

# Dev model: create dev from the current branch once a commit exists.
# Devmeta repositories keep a single main branch; dev belongs to the code repository.
if [ "$BRANCH_MODEL" = "dev" ] && [ "$PROFILE" = "project" ]; then
    if git show-ref --verify --quiet refs/heads/dev; then
        echo "Branch dev already exists – kept as is."
    elif git rev-parse HEAD &>/dev/null; then
        git checkout -b dev
    else
        echo -e "${YELLOW}Note:${NC} no commits yet – create dev after the first commit:"
        echo "  git checkout -b dev"
    fi
fi

echo ""
echo -e "${GREEN}Done!${NC} Project \"$PROJECT_NAME\" initialized."
if [ "$CLAUDE_KEPT" = true ]; then
    echo ""
    echo "CLAUDE.md is kept. The template CLAUDE.md with your values: $CLAUDE_BASE."
    echo "Carry its workflow sections into your CLAUDE.md."
fi
if [ "$SETTINGS" = manual ]; then
    echo ""
    settings_manual_note
elif [ "$HAD_SETTINGS" = true ]; then
    echo ""
    echo ".claude/settings.json is kept: the installer added the SessionStart handoff hook"
    echo "and \"autoCompactWindow\" if it was missing (WORKFLOW.md, \"Handoff after compaction\")."
fi
if [ "$HAD_SETTINGS" = true ] && [ ${#HIDE_ARG[@]} -gt 0 ]; then
    echo ""
    echo ".claude/settings.json is kept. To hide the assistant from commits, add to it:"
    echo '  "attribution": { "commit": "", "pr": "" }'
fi
CODE_WHERE="the project"
[ "$PROFILE" != "project" ] && CODE_WHERE="code/"
echo ""
echo "Next steps:"
echo "  1. Launch CC and say: 'Fill in the placeholders of CLAUDE.md and"
echo "     .context/blueprint.md from the code of $CODE_WHERE'"
if [ -z "$REMOTE_URL" ]; then
    echo "  2. Add remote: git remote add origin <url>"
fi
