#!/bin/bash
set -e

REPO="https://github.com/alekFil/workflow-template"
# Template source: a branch or tag of $REPO (WT_REF), or a local clone (WT_SOURCE).
# Examples:
#   curl -fsSL .../<ref>/scripts/install.sh | WT_REF=<ref> bash
#   WT_SOURCE=~/projects/workflow-template bash ~/projects/workflow-template/scripts/install.sh
# The same script installs the workflow into a new project and updates a project that
# has the install manifest. --yes: the update takes the default answers, no questions.
WT_REF="${WT_REF:-main}"
WT_SOURCE="${WT_SOURCE:-}"
BLUE='\033[0;34m'
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

ASSUME_YES=false
for arg in "$@"; do
    case "$arg" in
        --yes|-y) ASSUME_YES=true ;;
        *) echo -e "${RED}Error:${NC} unknown argument: $arg (expected: --yes)"; exit 1 ;;
    esac
done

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

# Check: current directory is the root of a git repository. In a linked worktree
# .git is a file, not a directory.
if [ ! -e ".git" ]; then
    echo -e "${RED}Error:${NC} current directory is not the root of a git repository."
    echo "Run first: git init"
    exit 1
fi

# The install manifest: the answers of the installation, the files the template owns
# with their hashes, and the template CLAUDE.md as installed (for the update diff).
MANIFEST_DIR=".claude/workflow-template"
MANIFEST="$MANIFEST_DIR/manifest"
CLAUDE_BASE="$MANIFEST_DIR/CLAUDE.md.installed"
CONF=".claude/workflow.conf"

TMPDIR_WT=$(mktemp -d /tmp/workflow-template-XXXXXX)
UPDATE_STARTED=false
UPDATE_BRANCH=""
PREV_BRANCH=""
cleanup() {
    local rc=$?
    rm -rf "$TMPDIR_WT"
    if [ "$rc" -ne 0 ] && [ "$UPDATE_STARTED" = true ]; then
        echo -e "${RED}The update stopped halfway.${NC} The working tree was clean before it; to undo:"
        if [ -n "$UPDATE_BRANCH" ]; then
            echo "  git checkout -f $PREV_BRANCH && git clean -fd -- .claude WORKFLOW.md && git branch -D $UPDATE_BRANCH"
        else
            echo "  git checkout -f -- . && git clean -fd -- .claude WORKFLOW.md"
        fi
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

    # Profile settings
    if [ "$PROFILE" != "project" ]; then
        set_conf CODE_DIR code
        set_conf CODE_REPO "${CODE_REPO:-}"
    fi
    if [ "$PROFILE" = "own-oss" ]; then
        # Public ADRs live in the code repository; the product file stays private here.
        set_conf DECISIONS_DIR code/docs/decisions
        rm -rf "$TEMPLATE_DIR/docs/decisions"
    fi
    if [ "$PROFILE" = "contribution" ]; then
        set_conf UPSTREAM_REPO "${UPSTREAM_REPO:-}"
        set_conf UPSTREAM_BRANCH "${UPSTREAM_BRANCH:-}"
        set_conf DECISIONS_DIR none
        set_conf PRODUCT_FILE none
        rm -rf "$TEMPLATE_DIR/docs"
    fi
    set_conf PROFILE "$PROFILE"
}
set_conf() { sed_inplace "s|^$1=.*|$1=$(sed_escape "$2")|" "$TEMPLATE_CONF"; }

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
# The hash of a template file in the manifest, empty if the file is not there.
manifest_hash() {
    awk -v p="$1" '$1 == "file" { h = $2; sub(/^file [^ ]+ /, ""); if ($0 == p) { print h; exit } }' "$MANIFEST"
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

# --- Update: bring a project with the manifest to the current template ---
update_workflow() {
    echo -e "${BLUE}workflow-template – updating the workflow of this project${NC}"
    echo ""

    PROFILE=$(manifest_answer PROFILE)
    PROJECT_NAME=$(manifest_answer PROJECT_NAME)
    COMM_LANG=$(manifest_answer COMM_LANG)
    CONTEXT_LANG=$(manifest_answer CONTEXT_LANG)
    CODE_LANG=$(manifest_answer CODE_LANG)
    PROFILE=${PROFILE:-project}
    BRANCH_MODEL=$(conf_value BRANCH_MODEL)
    MERGE_MODE=$(conf_value MERGE_MODE)
    BRANCH_MODEL=${BRANCH_MODEL:-trunk}
    MERGE_MODE=${MERGE_MODE:-local}
    CODE_REPO=$(conf_value CODE_REPO)
    UPSTREAM_REPO=$(conf_value UPSTREAM_REPO)
    UPSTREAM_BRANCH=$(conf_value UPSTREAM_BRANCH)

    # Git: a clean tree, so the update commit holds only the update. Workflow files
    # hidden from git (.git/info/exclude) get no branch and no commit.
    if [ -n "$(git status --porcelain)" ]; then
        echo -e "${RED}Error:${NC} the working tree has changes. Commit or stash them, then run the update again."
        exit 1
    fi
    local commit=true branch=""
    if git check-ignore -q "$CONF"; then
        commit=false
    elif [ "$PROFILE" = "project" ]; then
        # Devmeta context repositories keep a single branch: commit there.
        branch="feature/workflow-update-$(date +%Y-%m-%d)"
    fi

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
    lines+=$(grep '^installer ' "$MANIFEST" || true)
    write_manifest "$TMPDIR_WT/manifest" "${lines%$'\n'}"

    # workflow.conf: the project values stay; new keys of the template are added.
    local conf_add="$TMPDIR_WT/conf.add" key line comment conf_keys=()
    : > "$conf_add"
    while IFS= read -r key <&3; do
        grep -q "^$key=" "$CONF" 2>/dev/null && continue
        line=$(grep -m1 "^$key=" "$TEMPLATE_CONF")
        ask "New setting $key (default: ${line#*=}): " "${line#*=}"
        # workflow.conf is sourced by bash: quote a typed value, keep the default as is.
        if [ "$REPLY_VAL" != "${line#*=}" ]; then
            REPLY_VAL="'${REPLY_VAL//\'/\'\\\'\'}'"
        fi
        comment=$(awk -v key="$key" '/^#/ { buf = buf $0 "\n"; next }
            index($0, key "=") == 1 { printf "%s", buf; exit } { buf = "" }' "$TEMPLATE_CONF")
        { echo ""; [ -n "$comment" ] && printf '%s\n' "$comment"; echo "$key=$REPLY_VAL"; } >> "$conf_add"
        conf_keys+=("$key")
    done 3< <(sed -n 's/^\([A-Z_][A-Z0-9_]*\)=.*/\1/p' "$TEMPLATE_CONF")

    # .gitignore: the template block is rebuilt in place and stays one block.
    local gi_before="$TMPDIR_WT/gi.before" gi_after="$TMPDIR_WT/gi.after" gi_new="$TMPDIR_WT/gitignore"
    : > "$gi_before"; : > "$gi_after"
    if [ -f .gitignore ] && grep -qx '# workflow-template:start' .gitignore; then
        awk -v b="$gi_before" -v a="$gi_after" '
            /^# workflow-template:start$/ { inside = 1; seen = 1; next }
            inside { if (/^# workflow-template:end$/) inside = 0; next }
            { print > (seen ? a : b) }' .gitignore
        { cat "$gi_before"; gitignore_block "$(cat "$gi_before" "$gi_after")"; cat "$gi_after"; } > "$gi_new"
    elif [ -s .gitignore ]; then
        { cat .gitignore; echo ""; gitignore_block "$(cat .gitignore)"; } > "$gi_new"
    else
        gitignore_block "" > "$gi_new"
    fi
    local gi_changed=false
    cmp -s "$gi_new" .gitignore || gi_changed=true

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

    if [ ${#copies[@]} -eq 0 ] && [ ${#deletes[@]} -eq 0 ] && [ ! -s "$conf_add" ] \
        && [ "$gi_changed" = false ] && [ "$claude_changed" = false ] \
        && cmp -s "$TMPDIR_WT/manifest" "$MANIFEST"; then
        echo ""
        echo -e "${GREEN}Nothing to update.${NC} The workflow matches the template."
        [ ${#kept[@]} -gt 0 ] && { echo "Your changed template files (kept):"; printf '  %s\n' "${kept[@]}"; }
        return 0
    fi

    # Checked only now: a repeated run with nothing to update must not fail on the
    # branch of the previous run.
    if [ -n "$branch" ] && git show-ref --verify --quiet "refs/heads/$branch"; then
        echo -e "${RED}Error:${NC} branch $branch already exists. Merge or delete it, then run the update again."
        exit 1
    fi

    # Apply. The manifest goes last: an interrupted update leaves the old one.
    UPDATE_STARTED=true
    PREV_BRANCH=$(git branch --show-current)
    if [ -n "$branch" ]; then
        git checkout -q -b "$branch"
        UPDATE_BRANCH="$branch"
    fi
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
    cat "$conf_add" >> "$CONF"
    [ "$gi_changed" = true ] && cp "$gi_new" .gitignore
    mkdir -p "$MANIFEST_DIR"
    cp "$TEMPLATE_DIR/CLAUDE.md" "$CLAUDE_BASE"
    cp "$TMPDIR_WT/manifest" "$MANIFEST"

    if [ "$commit" = true ]; then
        git add -A .
        git commit -q -m "chore: update workflow from template"
    fi
    UPDATE_STARTED=false

    echo ""
    echo -e "${GREEN}Done!${NC} The workflow is updated."
    list() { [ $# -gt 1 ] && { echo "$1"; shift; printf '  %s\n' "$@"; }; true; }
    list "Replaced:" "${replaced[@]}"
    list "Added:" "${added[@]}"
    list "Deleted:" "${removed[@]}"
    list "Your changed template files (kept):" "${kept[@]}"
    list "Not added – a project file has the same name:" "${blocked[@]}"
    list "New settings in $CONF:" "${conf_keys[@]}"
    [ "$gi_changed" = true ] && echo "The template block of .gitignore is updated."
    [ "$claude_changed" = true ] && echo "CLAUDE.md is not changed: see the template diff above."
    if [ "$commit" = false ]; then
        echo "The workflow files are hidden from git: nothing is committed."
    elif [ -n "$branch" ]; then
        echo "Committed on $branch (from $PREV_BRANCH). Review it, then merge it as any task branch."
    else
        echo "Committed on $PREV_BRANCH."
    fi
}

# Choose the action by the state of the project.
if [ -f "$MANIFEST" ]; then
    update_workflow
    exit 0
fi
if [ -e "$CONF" ] || [ -e ".claude/skills" ]; then
    echo -e "${RED}Error:${NC} this project has a workflow without the install manifest ($MANIFEST)."
    echo "It was installed by an older install.sh or by hand. Move it to the manifest first"
    echo "(adopt-project); nothing is changed."
    exit 1
fi

# Check: directory is not empty
NON_GIT=$(find . -mindepth 1 -maxdepth 1 -not -name ".git" | wc -l)
if [ "$NON_GIT" -gt 0 ]; then
    echo -e "${YELLOW}Warning:${NC} directory is not empty."
    echo "  Will be overwritten: CLAUDE.md, WORKFLOW.md, .claude/, .context/"
    echo "  Kept if they exist: files in docs/"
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
echo "  Profile:        $PROFILE"
echo "  Project:        $PROJECT_NAME"
[ -n "${CODE_REPO:-}" ] && echo "  Code repo:      $CODE_REPO → code/"
[ -n "${UPSTREAM_REPO:-}" ] && echo "  Upstream:       $UPSTREAM_REPO ($UPSTREAM_BRANCH)"
[ -n "$REMOTE_URL" ] && echo "  Remote:         $REMOTE_URL"
echo "  Communication:  $COMM_LANG"
echo "  Context files:  $CONTEXT_LANG"
echo "  Code comments:  $CODE_LANG"
echo "  Workflow docs:  English"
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

echo ""

# Save existing .gitignore
EXISTING_GITIGNORE=""
[ -f ".gitignore" ] && EXISTING_GITIGNORE=$(cat .gitignore)

fetch_template
prepare_template

# Workflow files are replaced; project documents in docs/ are never overwritten.
for item in "$TEMPLATE_DIR"/* "$TEMPLATE_DIR"/.[!.]*; do
    [ -e "$item" ] || continue
    [ "$(basename "$item")" = "docs" ] && continue
    cp -a "$item" .
done
if [ -d "$TEMPLATE_DIR/docs" ]; then
    # Explicit check instead of "cp -n": its behavior differs between cp versions.
    # -L also keeps a broken symlink, which -e reports as missing.
    while IFS= read -r -d '' src; do
        dst="docs/${src#"$TEMPLATE_DIR/docs/"}"
        if [ -e "$dst" ] || [ -L "$dst" ]; then continue; fi
        mkdir -p "$(dirname "$dst")"
        cp "$src" "$dst"
    done < <(find "$TEMPLATE_DIR/docs" -type f -print0)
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

# Disable attribution in commits
if [[ "$HIDE_COMMITS" == "y" || "$HIDE_COMMITS" == "Y" ]]; then
    mkdir -p .claude
    echo '{
  "attribution": { "commit": "", "pr": "" }
}' > .claude/settings.json
fi

# Write the manifest: the files the template owns, their hashes, and the file the
# installer itself created. Before the initial commit, so the commit holds it.
MANIFEST_LINES=""
while IFS= read -r path; do
    MANIFEST_LINES+="file $(file_hash "$TEMPLATE_DIR/$path") $path"$'\n'
done < <(owned_files "$TEMPLATE_DIR")
if [[ "$HIDE_COMMITS" == "y" || "$HIDE_COMMITS" == "Y" ]]; then
    MANIFEST_LINES+="installer $(file_hash .claude/settings.json) .claude/settings.json"$'\n'
fi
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
echo ""
echo "Next steps:"
echo "  1. Launch CC and say: 'Read CLAUDE.md and help me fill in the remaining placeholders'"
[ -z "$REMOTE_URL" ] && echo "  2. Add remote: git remote add origin <url>"
