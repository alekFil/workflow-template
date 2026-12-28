#!/bin/bash
# Workflow helper: generated views over decisions and task cards.
#
#   workflow.sh adr-index   regenerate <DECISIONS_DIR>/README.md from ADR frontmatter
#   workflow.sh tasks       list open task cards (in-progress first, then by priority)
#   workflow.sh tasks --all also list rejected cards
#   workflow.sh roadmap     open task cards grouped by milestone, with dependencies
#   workflow.sh done        list closed tasks from "Closes-Task:" lines of commits,
#                           each slug once, in its newest closing commit
#   workflow.sh bootstrap   devmeta profiles: clone the code repository into
#                           CODE_DIR, add the upstream remote, install the leak guard
#   workflow.sh hosting     where pull requests live: github, gitlab or other
#   workflow.sh merge-state <branch> <target>
#                           NEW, OPEN, MERGED or CLOSED (plain git, no gh or glab)
#   workflow.sh watch-merge <branch> <target>
#                           wait until the branch is MERGED or CLOSED
#   workflow.sh finish-merge <branch> <target>
#                           after the merge: update <target>, delete the local branch
#                           and the attempt branches attempt/<slug>-<n> of its tasks;
#                           a batch branch also deletes the branches feature/<slug> of
#                           its tasks, here and on origin, when the batch holds them
#   workflow.sh update [--yes]
#                           update the workflow files from the template: runs
#                           install.sh of main (WT_REF, WT_SOURCE as for install.sh)
#   workflow.sh accept-ok <slug>
#                           mark <TASKS_DIR>/<slug>.accept.sh as checked by the second
#                           opinion: <slug>.accept.ok holds its SHA-256; the runner
#                           runs only a marked script
#   workflow.sh context-branch
#                           MERGE_MODE=pr: print the context branch for the next
#                           commit without a task card, create nothing; the date of a
#                           new one comes from WORKFLOW_DATE (YYYY-MM-DD) or today
#   workflow.sh context-commit -m <subject> [-m <paragraph>]... [--] <path>...
#                           MERGE_MODE=pr: commit the change of the paths (relative
#                           to the repository root) into the context branch; from the
#                           integration branch or a finished context branch switch to
#                           it, from another branch keep the branch and return the
#                           paths to its HEAD; never push
#
# Settings come from .claude/workflow.conf (shell syntax) at the repository root.
# Generated files are never edited by hand: on a merge conflict, rerun the command.
set -euo pipefail

# The context repository root is two levels above this script (.claude/scripts/),
# whatever the current directory is – also when called from inside code/.
SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
ROOT=$(cd "$(dirname "$SCRIPT")/../.." && pwd)
cd "$ROOT"

PROFILE="project"
BRANCH_MODEL="trunk"
CODE_DIR="."
CODE_REPO=""
UPSTREAM_REPO=""
HOSTING=""
MERGE_MODE="local"
DECISIONS_DIR="docs/decisions"
TASKS_DIR=".context/tasks"
# shellcheck disable=SC1091
[ -f .claude/workflow.conf ] && . .claude/workflow.conf

# Print one frontmatter field of a markdown file (empty if absent).
field() {
    awk -v key="$2" '
        NR == 1 && $0 == "---" { inside = 1; next }
        inside && $0 == "---" { exit }
        inside {
            k = $0; sub(/:.*/, "", k)
            if (k == key) {
                v = $0; sub(/^[^:]*:[ ]*/, "", v)
                gsub(/^"|"$/, "", v)
                print v; exit
            }
        }' "$1"
}

cell() {
    # A frontmatter value for a markdown table cell: "|" would end the cell.
    local v
    v=$(field "$1" "$2")
    printf '%s' "${v//|/\\|}"
}

adr_index() {
    if [ "$DECISIONS_DIR" = "none" ]; then
        echo "Decisions are not kept in this project (DECISIONS_DIR=none)."
        return 0
    fi
    # Public decisions live inside the code repository: never create it by accident.
    local public=0
    if [ "$CODE_DIR" != "." ] && [[ "$DECISIONS_DIR" == "$CODE_DIR"/* ]]; then
        public=1
        if [ ! -d "$CODE_DIR/.git" ]; then
            echo "$CODE_DIR is not cloned yet – run: .claude/scripts/workflow.sh bootstrap"
            return 1
        fi
    fi
    mkdir -p "$DECISIONS_DIR"
    local out="$DECISIONS_DIR/README.md" active="" archived="" legacy=0 f id title status date ref sup
    for f in $(ls -r "$DECISIONS_DIR"/*.md 2>/dev/null | grep -v '/README\.md$' || true); do
        [ -n "$(field "$f" legacy-id)" ] && legacy=1
    done
    for f in $(ls -r "$DECISIONS_DIR"/*.md 2>/dev/null | grep -v '/README\.md$' || true); do
        id=$(basename "$f" .md)
        title=$(cell "$f" title)
        status=$(field "$f" status)
        date=$(field "$f" date)
        ref=$(field "$f" legacy-id)
        sup=$(field "$f" superseded-by)
        if [ "$status" = "accepted" ]; then
            if [ "$legacy" = 1 ]; then
                active+="| $date | [$title]($id.md) | ${ref:-–} |"$'\n'
            else
                active+="| $date | [$title]($id.md) |"$'\n'
            fi
        else
            [ -n "$sup" ] && sup="[$sup]($sup.md)"
            archived+="| $date | [$title]($id.md) | $status | ${sup:-–} |"$'\n'
        fi
    done
    {
        echo "# Architecture decisions"
        echo ""
        if [ "$public" = 1 ]; then
            # Public repository: no references to the private workflow.
            echo "<!-- Generated index. Do not edit by hand. -->"
            echo ""
            echo "One file per decision: \`YYYY-MM-DD-<slug>.md\`."
        else
            echo "<!-- Generated by .claude/scripts/workflow.sh adr-index. Do not edit by hand. -->"
            echo ""
            echo "One file per decision: \`YYYY-MM-DD-<slug>.md\`. New decisions – \`/record\`."
        fi
        echo ""
        echo "## Active"
        echo ""
        if [ "$legacy" = 1 ]; then
            echo "| Date | Decision | Former number |"
            echo "| --- | --- | --- |"
        else
            echo "| Date | Decision |"
            echo "| --- | --- |"
        fi
        printf "%s" "$active"
        if [ -n "$archived" ]; then
            echo ""
            echo "## Superseded and rejected"
            echo ""
            echo "| Date | Decision | Status | Replaced by |"
            echo "| --- | --- | --- | --- |"
            printf "%s" "$archived"
        fi
    } > "$out"
    echo "Index updated → $out"
}

tasks() {
    local all="${1:-}" f slug title status prio rows="" t=$'\t'
    for f in "$TASKS_DIR"/*.md; do
        [ -e "$f" ] || continue
        slug=$(basename "$f" .md)
        title=$(cell "$f" title)
        status=$(field "$f" status)
        prio=$(field "$f" priority)
        # Rows are tab-separated: a title may contain "|".
        case "$status" in
            in-progress) rows+="0$t${prio:-9}$t$status$t$slug$t$title"$'\n' ;;
            next) rows+="1$t${prio:-9}$t$status$t$slug$t$title"$'\n' ;;
            rejected) [ "$all" = "--all" ] && rows+="2$t${prio:-9}$t$status$t$slug$t$title"$'\n' ;;
        esac
    done
    if [ -z "$rows" ]; then
        echo "No open tasks in $TASKS_DIR."
        return 0
    fi
    echo "| Priority | Status | Task | Title |"
    echo "| --- | --- | --- | --- |"
    printf "%s" "$rows" | sort -t"$t" -k1,1n -k2,2n -k4,4 \
        | awk -F'\t' '{ printf "| %s | %s | %s | %s |\n", $2, $3, $4, $5 }'
}

roadmap() {
    # Open cards grouped by the optional "milestone" field; cards without it go last.
    # Milestones sort as versions (v2 before v10). Waiting cards show what they wait
    # for and what the wait blocks.
    local f slug title status prio ms rows="" t=$'\t'
    for f in "$TASKS_DIR"/*.md; do
        [ -e "$f" ] || continue
        status=$(field "$f" status)
        case "$status" in next | in-progress) ;; *) continue ;; esac
        slug=$(basename "$f" .md)
        title=$(cell "$f" title)
        prio=$(field "$f" priority)
        ms=$(field "$f" milestone)
        # Rows are tab-separated: a title or a wait may contain "|".
        rows+="$([ -n "$ms" ] && echo 0 || echo 1)$t$ms"
        rows+="$t$([ "$status" = in-progress ] && echo 0 || echo 1)$t${prio:-9}"
        rows+="$t$status$t$slug$t$title$t$(cell "$f" depends)$t$(cell "$f" waits)"
        rows+="$t$(cell "$f" blocks)"$'\n'
    done
    if [ -z "$rows" ]; then
        echo "No open tasks in $TASKS_DIR."
        return 0
    fi
    printf "%s" "$rows" | sort -t"$t" -k1,1n -k2,2V -k3,3n -k4,4n -k6,6 | awk -F'\t' '
        NR == 1 || $2 != ms {
            ms = $2
            printf "%s## %s\n\n", (NR > 1 ? "\n" : ""), (ms == "" ? "No milestone" : ms)
            print "| Priority | Status | Task | Title | Depends | Waits | Blocks |"
            print "| --- | --- | --- | --- | --- | --- | --- |"
        }
        { printf "| %s | %s | %s | %s | %s | %s | %s |\n", $4, $5, $6, $7, $8, $9, $10 }'
}

done_tasks() {
    # A closed task is a line "Closes-Task: <slug>" in the commit that deletes the card
    # (in the context repository); "Milestone: <value>" is optional. The lines may sit
    # in any paragraph: git sees trailers only in the last one, and a separate
    # "Co-Authored-By:" paragraph after them would hide the task.
    # A task closed twice (a rerun of a run that had already closed it) shows once, in
    # its newest closing commit: git log goes from new to old, so a slug already seen
    # is dropped from older commits, and a commit left without slugs is not printed.
    # Each commit starts with a header line marked by \036, then its message.
    git log --date=short --format='%x1e%h %ad%n%B' | awk '
        function flush() {
            if (head != "" && slugs != "") printf "%s %s %s\n", head, slugs, ms
            head = ""; slugs = ""; ms = ""
        }
        # The value: one token of a-z0-9-, optional blanks around it (CRLF too).
        function value(line, key,    v) {
            v = substr(line, length(key) + 1)
            sub(/^[ \t]+/, "", v)
            sub(/[ \t\r]+$/, "", v)
            return v ~ /^[a-z0-9-]+$/ ? v : ""
        }
        index($0, "\036") == 1 { flush(); head = substr($0, 2); next }
        index($0, "Closes-Task:") == 1 {
            v = value($0, "Closes-Task:")
            if (v != "" && !seen[v]++) slugs = slugs (slugs == "" ? "" : ",") v
            next
        }
        index($0, "Milestone:") == 1 {
            v = value($0, "Milestone:")
            if (v != "") ms = ms (ms == "" ? "" : ",") v
        }
        END { flush() }'
}

bootstrap() {
    if [ "$CODE_DIR" = "." ]; then
        echo "Profile \"$PROFILE\" keeps code in this repository – nothing to do."
        return 0
    fi
    if [ ! -d "$CODE_DIR/.git" ]; then
        if [ -z "$CODE_REPO" ]; then
            echo "CODE_REPO is empty in .claude/workflow.conf – clone the code into $CODE_DIR manually."
            return 1
        fi
        git clone "$CODE_REPO" "$CODE_DIR"
    fi
    if [ -n "$UPSTREAM_REPO" ] && ! git -C "$CODE_DIR" remote get-url upstream &>/dev/null; then
        git -C "$CODE_DIR" remote add upstream "$UPSTREAM_REPO"
        git -C "$CODE_DIR" fetch upstream
    fi
    if [ "$BRANCH_MODEL" = "dev" ] && [ "$PROFILE" = "own-oss" ] \
        && ! git -C "$CODE_DIR" show-ref --verify --quiet refs/heads/dev; then
        if git -C "$CODE_DIR" show-ref --verify --quiet refs/remotes/origin/dev; then
            git -C "$CODE_DIR" branch dev origin/dev
        else
            git -C "$CODE_DIR" branch dev
            echo "Created branch dev in $CODE_DIR (BRANCH_MODEL=dev)."
        fi
    fi
    # The code repository must never receive workflow files. The hook lives in
    # .git/hooks of the code repository, so it is not committed and not pushed.
    local hooks_path hook
    hooks_path=$(git -C "$CODE_DIR" config --get core.hooksPath || true)
    if [ -n "$hooks_path" ]; then
        echo "Warning: $CODE_DIR sets core.hooksPath=$hooks_path – the leak guard in"
        echo "  .git/hooks would not run. Add the check to that hook manager instead."
    fi
    hook="$CODE_DIR/.git/hooks/pre-commit"
    if [ -e "$hook" ] && ! grep -q 'workflow-template devmeta' "$hook"; then
        echo "Warning: $hook already exists and is not the leak guard – left as is."
        echo "  Add a check that rejects CLAUDE.md, WORKFLOW.md, .claude/, .context/."
        return 0
    fi
    cat > "$hook" <<'HOOK'
#!/bin/bash
# Installed by .claude/scripts/workflow.sh bootstrap (workflow-template devmeta).
# Blocks workflow files from entering this code repository.
# Override for a deliberate change: WT_ALLOW_WORKFLOW_FILES=1 git commit ...
[ "${WT_ALLOW_WORKFLOW_FILES:-}" = "1" ] && exit 0
leaked=$(git diff --cached --name-only | grep -E '^(CLAUDE\.md|WORKFLOW\.md|\.claude/|\.context/)' || true)
if [ -n "$leaked" ]; then
    echo "pre-commit: workflow files must stay in the devmeta repository:"
    echo "$leaked" | sed 's/^/  /'
    exit 1
fi
HOOK
    chmod +x "$hook"
    echo "Code repository ready → $CODE_DIR (leak guard: $hook)"
}

hosting() {
    # HOSTING wins; otherwise the host name of origin decides. A self-hosted server
    # with a neutral domain needs HOSTING in .claude/workflow.conf.
    if [ -n "$HOSTING" ]; then
        echo "$HOSTING"
        return 0
    fi
    local host
    host=$(git -C "$CODE_DIR" remote get-url origin 2>/dev/null || true)
    host=${host#*://}
    host=${host#*@}
    host=${host%%[:/]*}
    case "$host" in
        *github*) echo github ;;
        *gitlab*) echo gitlab ;;
        *) echo other ;;
    esac
}

# The remote that receives the merge: a contribution is merged upstream.
target_remote() {
    if [ "$PROFILE" = "contribution" ]; then echo upstream; else echo origin; fi
}

# Is the work of a commit in the target? The hosting may keep the commits
# (fast-forward, merge commit), rewrite them (rebase) or squash them.
contains_work() {
    local rev="$1" target="$2" picked tree
    git -C "$CODE_DIR" merge-base --is-ancestor "$rev" "$target" && return 0
    picked=$(git -C "$CODE_DIR" cherry "$target" "$rev") || return 1
    grep -q '^+' <<< "$picked" || return 0
    # Squash: merging the commit again would change nothing (git 2.38+).
    tree=$(git -C "$CODE_DIR" merge-tree --write-tree "$target" "$rev" 2>/dev/null) || return 1
    [ "$tree" = "$(git -C "$CODE_DIR" rev-parse "$target^{tree}")" ]
}

# Is the work of a local branch in the remote target?
is_merged() {
    contains_work "refs/heads/$1" "$2"
}

# Print NEW (never pushed), OPEN, MERGED or CLOSED (the remote branch is gone, its
# work is not in the target). Return 1 when the remote does not answer.
merge_state() {
    local branch="$1" target="$2" remote heads
    remote=$(target_remote)
    # The upstream must be the branch itself: a branch created from origin/main may
    # track main.
    if [ "$(git -C "$CODE_DIR" config "branch.$branch.merge" || true)" != "refs/heads/$branch" ]; then
        echo NEW
        return 0
    fi
    # Look at the branch before the target: a merge that lands in between is then
    # seen as merged, not as closed.
    heads=$(GIT_TERMINAL_PROMPT=0 git -C "$CODE_DIR" ls-remote origin "refs/heads/$branch" 2>/dev/null) || return 1
    GIT_TERMINAL_PROMPT=0 git -C "$CODE_DIR" fetch -q "$remote" \
        "+refs/heads/$target:refs/remotes/$remote/$target" 2>/dev/null || return 1
    if is_merged "$branch" "refs/remotes/$remote/$target"; then
        echo MERGED
    elif [ -n "$heads" ]; then
        echo OPEN
    else
        echo CLOSED
    fi
}

watch_merge() {
    # Network failures do not end the wait.
    local state
    while true; do
        state=$(merge_state "$1" "$2") || state=""
        case "$state" in
            NEW | MERGED | CLOSED)
                echo "$state $1 → $2"
                return 0
                ;;
        esac
        sleep "${WATCH_INTERVAL:-15}"
    done
}

# Print the "Closes-Task:" values of the commits that git log selects with the
# arguments, one per line.
closes_task() {
    git -C "$CODE_DIR" log --format='%x1e%n%B' "$@" | awk '
        index($0, "Closes-Task:") == 1 {
            v = substr($0, length("Closes-Task:") + 1)
            sub(/^[ \t]+/, "", v)
            sub(/[ \t\r]+$/, "", v)
            if (v ~ /^[a-z0-9-]+$/) print v
        }'
}

# Print the slugs of "Closes-Task:" in the commits of the branch that the local target
# lacks: one for a task branch, several for a batch branch. When the local target
# already holds the branch (pulled before), its newest earlier value without the branch
# from the reflog stands in. Without such a value nothing is printed: a guess never
# reaches into the history of the target, where other tasks are.
task_slugs() {
    local branch="refs/heads/$1" target="refs/heads/$2" base="" sha
    if git -C "$CODE_DIR" show-ref --verify --quiet "$target"; then
        for sha in $(git -C "$CODE_DIR" rev-parse "$target") \
            $(git -C "$CODE_DIR" reflog show --format=%H -n 100 "$target" 2>/dev/null || true); do
            git -C "$CODE_DIR" cat-file -e "$sha^{commit}" 2>/dev/null || continue
            if ! git -C "$CODE_DIR" merge-base --is-ancestor "$branch" "$sha"; then
                base="$sha"
                break
            fi
        done
    fi
    if [ -n "$base" ]; then closes_task "$branch" --not "$base"; fi
}

# Print the local attempt branches attempt/<slug>-<n> of the tasks of a branch, the
# slugs from task_slugs. Without slugs the slug is the last part of the branch name.
task_attempts() {
    local slugs="$2" slug ref
    if [ -z "$slugs" ] && [[ "${1##*/}" =~ ^[a-z0-9-]+$ ]]; then
        slugs="${1##*/}"
    fi
    for ref in $(git -C "$CODE_DIR" for-each-ref --format='%(refname)' refs/heads/attempt/); do
        for slug in $slugs; do
            if [[ "$ref" =~ ^refs/heads/attempt/${slug}-[0-9]+$ ]]; then
                echo "${ref#refs/heads/}"
                break
            fi
        done
    done
}

# Does the branch hold all the work of the task branch? The batch branch may be rebased
# by /close, so the same changes under other hashes count too.
holds() {
    local batch="$1" task="$2" picked
    git -C "$CODE_DIR" merge-base --is-ancestor "$task" "$batch" && return 0
    picked=$(git -C "$CODE_DIR" cherry "$batch" "$task") || return 1
    ! grep -q '^+' <<< "$picked"
}

# Print "<name> <local tip or -> <origin tip or ->" for each branch feature/<slug> of
# the slugs other than the branch itself. The third argument is the ls-remote output of
# origin for refs/heads/feature/*; "-" there means origin did not answer.
task_branches() {
    local branch="$1" heads="$3" slug name here there
    for slug in $2; do
        name="feature/$slug"
        [ "$name" = "$branch" ] && continue
        here=$(git -C "$CODE_DIR" rev-parse -q --verify "refs/heads/$name" || true)
        there=""
        if [ "$heads" != "-" ]; then
            there=$(awk -v ref="refs/heads/$name" '$2 == ref { print $1 }' <<< "$heads")
        fi
        [ -z "$here" ] && [ -z "$there" ] && continue
        echo "$name ${here:--} ${there:--}"
    done
}

finish_merge() {
    local branch="$1" target="$2" state current remote attempts name deleted="" kept=""
    local slugs heads="" tasks here there gone="" left="" origin_down=0
    remote=$(target_remote)
    state=$(merge_state "$branch" "$target") || { echo "The remote does not answer – try again later."; return 1; }
    if [ "$state" != "MERGED" ]; then
        echo "$branch is $state, not MERGED – nothing is changed."
        return 1
    fi
    # Before the target moves: the local target tells the commits of the task.
    slugs=$(task_slugs "$branch" "$target")
    attempts=$(task_attempts "$branch" "$slugs")
    if [ -n "$slugs" ]; then
        heads=$(GIT_TERMINAL_PROMPT=0 git -C "$CODE_DIR" ls-remote origin "refs/heads/feature/*" 2>/dev/null) \
            || { heads="-"; origin_down=1; }
    fi
    tasks=$(task_branches "$branch" "$slugs" "$heads")
    current=$(git -C "$CODE_DIR" branch --show-current)
    if [ "$current" = "$branch" ]; then
        if ! git -C "$CODE_DIR" diff --quiet HEAD; then
            echo "$branch is merged, but it has uncommitted changes – nothing is changed."
            return 1
        fi
        git -C "$CODE_DIR" checkout -q "$target"
        current="$target"
    fi
    if [ "$current" = "$target" ]; then
        git -C "$CODE_DIR" merge -q --ff-only "refs/remotes/$remote/$target"
    else
        # Another branch is checked out: move the target without touching the work tree.
        git -C "$CODE_DIR" fetch -q "$remote" "refs/heads/$target:refs/heads/$target"
    fi
    # The branches of the tasks of a batch: before the batch branch goes, it proves
    # that it holds them. Only a branch it holds is deleted, here and on origin.
    while read -r name here there; do
        [ -n "$name" ] || continue
        if [ "$here" != "-" ]; then
            if holds "refs/heads/$branch" "$here" && git -C "$CODE_DIR" branch -q -D "$name" 2>/dev/null; then
                gone+="${gone:+, }$name"
            else
                left+="${left:+, }$name"
            fi
        fi
        if [ "$there" != "-" ]; then
            if git -C "$CODE_DIR" cat-file -e "$there^{commit}" 2>/dev/null \
                && holds "refs/heads/$branch" "$there" \
                && GIT_TERMINAL_PROMPT=0 git -C "$CODE_DIR" push -q \
                    "--force-with-lease=refs/heads/$name:$there" origin ":refs/heads/$name" 2>/dev/null; then
                gone+="${gone:+, }origin/$name"
            else
                left+="${left:+, }origin/$name"
            fi
        fi
    done <<< "$tasks"
    # -D: after a rebase merge the hashes differ; is_merged has proved the work is in.
    git -C "$CODE_DIR" branch -q -D "$branch"
    # An attempt is never merged, so -D. One that git keeps (checked out in a worktree)
    # does not stop the rest.
    for name in $attempts; do
        if git -C "$CODE_DIR" branch -q -D "$name" 2>/dev/null; then
            deleted+="${deleted:+, }$name"
        else
            kept+="${kept:+, }$name"
        fi
    done
    git -C "$CODE_DIR" fetch -q --prune origin || true
    echo "$target updated to $(git -C "$CODE_DIR" rev-parse --short "$target"), local branch $branch deleted."
    if [ -n "$deleted" ]; then
        echo "Attempt branches deleted: $deleted."
    fi
    if [ -n "$kept" ]; then
        echo "Attempt branches kept: $kept."
    fi
    if [ -n "$gone" ]; then
        echo "Task branches deleted: $gone."
    fi
    if [ -n "$left" ]; then
        echo "Task branches kept: $left."
    fi
    if [ "$origin_down" = 1 ]; then
        echo "origin did not answer: the task branches there are not checked."
    fi
    return 0
}

update() {
    # install.sh of the template updates a project with the install manifest. It runs
    # from a file, not from a pipe: its questions read the terminal or stdin.
    if [ -n "${WT_SOURCE:-}" ]; then
        bash "$WT_SOURCE/scripts/install.sh" "$@"
        return
    fi
    local ref="${WT_REF:-main}" installer rc=0
    installer=$(mktemp "${TMPDIR:-/tmp}/wt-install-XXXXXX")
    if ! curl -fsSL "https://raw.githubusercontent.com/alekFil/workflow-template/$ref/scripts/install.sh" -o "$installer"; then
        rm -f "$installer"
        echo "Failed to download install.sh ($ref)."
        return 1
    fi
    WT_REF="$ref" bash "$installer" "$@" || rc=$?
    rm -f "$installer"
    return "$rc"
}

accept_ok() {
    local slug="${1:-}" script hash
    if ! [[ "$slug" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then
        echo "Usage: workflow.sh accept-ok <slug>" >&2
        exit 2
    fi
    script="$TASKS_DIR/$slug.accept.sh"
    if [ ! -f "$script" ]; then
        echo "No $script: nothing to mark." >&2
        exit 1
    fi
    if command -v sha256sum >/dev/null 2>&1; then
        hash=$(sha256sum < "$script")
    else
        hash=$(shasum -a 256 < "$script")
    fi
    hash=${hash%% *}
    printf '%s  %s\n' "$hash" "$slug.accept.sh" > "$TASKS_DIR/$slug.accept.ok"
    echo "$TASKS_DIR/$slug.accept.ok: $hash"
}

# Context branch (MERGE_MODE=pr): one branch feature/context-<date>[-<n>] holds every
# change without a task card until /close opens its pull request. The project profile
# only: the git commands run in the repository root.
CONTEXT_RE='^feature/context-[0-9]{4}-[0-9]{2}-[0-9]{2}(-[0-9]+)?$'

die() {
    echo "$*" >&2
    exit 1
}

integration_branch() {
    if [ "$BRANCH_MODEL" = "dev" ]; then echo dev; else echo main; fi
}

context_need() {
    if [ "$MERGE_MODE" != "pr" ]; then
        die "No context branch with MERGE_MODE=$MERGE_MODE: changes without a task go straight to $(integration_branch)."
    fi
    if [ "$PROFILE" != "project" ]; then
        die "No context branch with PROFILE=$PROFILE: the context repository has only main."
    fi
    if [ -n "${WORKFLOW_DATE:-}" ] && ! [[ "$WORKFLOW_DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
        die "WORKFLOW_DATE must be YYYY-MM-DD, not \"$WORKFLOW_DATE\"."
    fi
}

# Sort the local context branches into open (CTX_OPEN) and finished (CTX_DONE) ones.
# A branch is finished when it was pushed (its upstream is the branch itself) and
# origin has it no more, or its version on origin is in the integration branch.
# The fetch leaves the version on origin in refs/remotes/origin/<branch>.
context_scan() {
    local b there fetch=() locals
    CTX_INT=$(integration_branch)
    CTX_OPEN=()
    CTX_DONE=()
    CTX_HEADS=$(GIT_TERMINAL_PROMPT=0 git ls-remote origin "refs/heads/feature/context-*" 2>/dev/null) \
        || die "origin does not answer – nothing is changed."
    locals=$(git for-each-ref --format='%(refname)' refs/heads/feature/ \
        | sed 's|^refs/heads/||' | grep -E "$CONTEXT_RE" | sort -V || true)
    for b in $locals; do
        if [ -n "$(remote_tip "$b")" ]; then
            fetch+=("+refs/heads/$b:refs/remotes/origin/$b")
        fi
    done
    GIT_TERMINAL_PROMPT=0 git fetch -q origin "+refs/heads/$CTX_INT:refs/remotes/origin/$CTX_INT" \
        "${fetch[@]}" 2>/dev/null || die "origin does not answer – nothing is changed."
    for b in $locals; do
        if [ "$(git config "branch.$b.merge" || true)" != "refs/heads/$b" ]; then
            CTX_OPEN+=("$b")
            continue
        fi
        there=$(remote_tip "$b")
        if [ -z "$there" ] || contains_work "$there" "refs/remotes/origin/$CTX_INT"; then
            CTX_DONE+=("$b")
        else
            CTX_OPEN+=("$b")
        fi
    done
}

# The tip of a branch on origin from CTX_HEADS, empty when origin has no such branch.
remote_tip() {
    awk -v ref="refs/heads/$1" '$2 == ref { print $1 }' <<< "$CTX_HEADS"
}

# Set CTX_NAME to the context branch of the next commit; CTX_NEW=1 when it does not
# exist yet. A name taken here or on origin gets the suffix -2, -3 and so on.
context_name() {
    local date n=1
    if [ ${#CTX_OPEN[@]} -gt 1 ]; then
        die "More than one open context branch: ${CTX_OPEN[*]} – close or merge the extra ones."
    fi
    if [ ${#CTX_OPEN[@]} -eq 1 ]; then
        CTX_NAME=${CTX_OPEN[0]}
        CTX_NEW=0
        return 0
    fi
    date=${WORKFLOW_DATE:-$(date +%F)}
    CTX_NAME="feature/context-$date"
    while git show-ref --verify --quiet "refs/heads/$CTX_NAME" || [ -n "$(remote_tip "$CTX_NAME")" ]; do
        n=$((n + 1))
        CTX_NAME="feature/context-$date-$n"
    done
    CTX_NEW=1
}

context_branch() {
    context_need
    context_scan
    context_name
    echo "$CTX_NAME"
}

# Print the tree of the commit $1 with the patch file $2 applied, in a temporary index.
# Fails when the patch does not apply. The index stays in $CTX_TMP/index for hooks.
tree_with_patch() {
    rm -f "$CTX_TMP/index"
    GIT_INDEX_FILE="$CTX_TMP/index" git read-tree "$1" \
        && GIT_INDEX_FILE="$CTX_TMP/index" git apply --cached --3way "$2" >/dev/null 2>"$CTX_TMP/apply.err" \
        && GIT_INDEX_FILE="$CTX_TMP/index" git write-tree
}

# Print the new tip after the unpushed commits of the finished context branches are
# put on the tip $1 (UC9). The pushed version is refs/remotes/origin/<branch>. The
# pushed version of a branch that git no longer knows (pruned after the deletion) is
# its newest commit whose work is in the integration branch. When no commit of the
# branch is there (deleted without a merge), pushed and unpushed commits cannot be told
# apart: none moves, the branch keeps them. A commit whose patch the integration branch
# already has (git cherry), or that changes nothing on the tip, is skipped: a finished
# branch stays and is seen again by the next new context branch.
carry_unpushed() {
    local tip="$1" b pushed c tree range an ae ad merged
    for b in ${CTX_DONE[@]+"${CTX_DONE[@]}"}; do
        pushed=$(git rev-parse -q --verify "refs/remotes/origin/$b" || true)
        if [ -z "$pushed" ]; then
            for c in $(git rev-list --first-parent "refs/heads/$b"); do
                if contains_work "$c" "refs/remotes/origin/$CTX_INT"; then
                    pushed=$c
                    break
                fi
            done
            if [ "$pushed" = "$(git merge-base "refs/heads/$b" "refs/remotes/origin/$CTX_INT")" ]; then
                echo "$b: nothing of it is merged and its pushed version is unknown – its commits stay there." >&2
                continue
            fi
        fi
        range=("refs/heads/$b" --not "refs/remotes/origin/$CTX_INT")
        [ -n "$pushed" ] && range+=("$pushed")
        merged=$(git cherry "refs/remotes/origin/$CTX_INT" "refs/heads/$b" | sed -n 's/^- //p')
        for c in $(git rev-list --reverse --no-merges "${range[@]}"); do
            grep -qx "$c" <<< "$merged" && continue
            git diff-tree -p --binary --full-index --no-renames "$c^" "$c" > "$CTX_TMP/carry.patch"
            # An empty commit has no patch to apply.
            [ -s "$CTX_TMP/carry.patch" ] || continue
            tree=$(tree_with_patch "$tip" "$CTX_TMP/carry.patch") \
                || die "Commit $(git rev-parse --short "$c") of $b does not apply to a new context branch – nothing is changed."
            [ "$tree" = "$(git rev-parse "$tip^{tree}")" ] && continue
            git log -1 --format=%B "$c" > "$CTX_TMP/carry.msg"
            { read -r an; read -r ae; read -r ad; } < <(git log -1 --format='%an%n%ae%n%ad' --date=raw "$c")
            tip=$(GIT_AUTHOR_NAME=$an GIT_AUTHOR_EMAIL=$ae GIT_AUTHOR_DATE=$ad \
                git commit-tree "$tree" -p "$tip" -F "$CTX_TMP/carry.msg")
        done
    done
    echo "$tip"
}

# Return the named files ($CTX_TMP/files) to HEAD in the index and the work tree.
paths_to_head() {
    local f
    while IFS= read -r -d '' f; do
        if git cat-file -e "HEAD:$f" 2>/dev/null; then
            GIT_LITERAL_PATHSPECS=1 git restore -q --source=HEAD --staged --worktree -- "$f"
        else
            GIT_LITERAL_PATHSPECS=1 git rm -q --cached --ignore-unmatch -- "$f" >/dev/null
            rm -f -- "$f"
        fi
    done < "$CTX_TMP/files"
}

context_usage() {
    echo "Usage: workflow.sh context-commit -m <subject> [-m <paragraph>]... [--] <path>..." >&2
    exit 2
}

context_commit() {
    local msgs=() paths=() cur head tip old tree new index
    while [ $# -gt 0 ]; do
        case "$1" in
            -m)
                [ $# -ge 2 ] || context_usage
                msgs+=("$2")
                shift 2
                ;;
            --)
                shift
                paths+=("$@")
                break
                ;;
            -*) context_usage ;;
            *)
                paths+=("$1")
                shift
                ;;
        esac
    done
    { [ ${#msgs[@]} -gt 0 ] && [ ${#paths[@]} -gt 0 ]; } || context_usage
    context_need
    cur=$(git symbolic-ref -q --short HEAD) || die "HEAD is detached – nothing is changed."
    head=$(git rev-parse --verify -q HEAD) || die "No commit on $cur yet – nothing is changed."
    context_scan
    context_name
    CTX_TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-context-XXXXXX")
    trap 'rm -rf "$CTX_TMP"' EXIT
    index=$(git rev-parse --git-path index)
    [ -f "$index" ] && cp "$index" "$CTX_TMP/index.saved"

    # The change of the paths against HEAD: new, changed and deleted files.
    GIT_INDEX_FILE="$CTX_TMP/change" git read-tree "$head"
    GIT_INDEX_FILE="$CTX_TMP/change" git add -A -- "${paths[@]}" 2>"$CTX_TMP/add.err" \
        || die "$(cat "$CTX_TMP/add.err") – nothing is changed."
    GIT_INDEX_FILE="$CTX_TMP/change" git diff --cached --binary --full-index --no-renames "$head" \
        > "$CTX_TMP/change.patch"
    GIT_INDEX_FILE="$CTX_TMP/change" git diff --cached --name-only --no-renames -z "$head" \
        > "$CTX_TMP/files"
    [ -s "$CTX_TMP/change.patch" ] || die "The paths have no change against HEAD – nothing is committed."

    if [ "$CTX_NEW" = 0 ] && [ "$cur" = "$CTX_NAME" ]; then
        if git add -A -- "${paths[@]}" && git commit -q "${msgs[@]/#/-m}" -- "${paths[@]}"; then
            echo "Committed to $CTX_NAME: $(git log -1 --format='%h %s')"
            return 0
        fi
        [ -f "$CTX_TMP/index.saved" ] && cp "$CTX_TMP/index.saved" "$index"
        die "git commit refused – nothing is committed."
    fi

    # Build the commit on the tip of the context branch without touching the work tree.
    if [ "$CTX_NEW" = 1 ]; then
        old=""
        tip=$(carry_unpushed "$(git rev-parse "refs/remotes/origin/$CTX_INT")")
    else
        old=$(git rev-parse "refs/heads/$CTX_NAME")
        tip=$old
    fi
    tree=$(tree_with_patch "$tip" "$CTX_TMP/change.patch") \
        || die "The change does not apply to $CTX_NAME – nothing is changed."
    if [ "$tree" = "$(git rev-parse "$tip^{tree}")" ]; then
        die "$CTX_NAME already holds this change – nothing is changed."
    fi
    # Paragraphs as git commit -m makes them; the hooks see the cleaned message.
    printf '%s\n\n' "${msgs[@]}" | git stripspace > "$CTX_TMP/msg"
    # git commit runs these hooks; commit-tree does not, so run them here.
    GIT_INDEX_FILE="$CTX_TMP/index" git hook run --ignore-missing pre-commit \
        || die "The pre-commit hook refused – nothing is changed."
    git hook run --ignore-missing commit-msg -- "$CTX_TMP/msg" \
        || die "The commit-msg hook refused – nothing is changed."
    new=$(git commit-tree "$tree" -p "$tip" -F "$CTX_TMP/msg")

    git update-ref "refs/heads/$CTX_NAME" "$new" "$old"
    paths_to_head
    # From the integration branch or a finished context branch the owner moves along.
    if [ "$cur" != "$CTX_INT" ] && [[ " ${CTX_DONE[*]-} " != *" $cur "* ]]; then
        echo "Committed to $CTX_NAME: $(git log -1 --format='%h %s' "$new")"
    else
        if ! git checkout -q "$CTX_NAME" 2>"$CTX_TMP/checkout.err"; then
            # Roll back: the branch, the index, the change in the work tree.
            if [ -n "$old" ]; then
                git update-ref "refs/heads/$CTX_NAME" "$old" "$new"
            else
                git update-ref -d "refs/heads/$CTX_NAME" "$new"
            fi
            [ -f "$CTX_TMP/index.saved" ] && cp "$CTX_TMP/index.saved" "$index"
            git apply --binary "$CTX_TMP/change.patch"
            sed 's/^/  /' "$CTX_TMP/checkout.err" >&2
            die "Other uncommitted files block the switch to $CTX_NAME – nothing is changed."
        fi
        echo "Committed to $CTX_NAME: $(git log -1 --format='%h %s' "$new")"
        echo "Switched to $CTX_NAME."
    fi
}

need_branches() {
    if [ $# -ne 3 ]; then
        echo "Usage: workflow.sh $1 <branch> <target>"
        exit 1
    fi
    if ! git -C "$CODE_DIR" show-ref --verify --quiet "refs/heads/$2"; then
        echo "No local branch $2."
        exit 1
    fi
}

case "${1:-}" in
    hosting) hosting ;;
    merge-state) need_branches "$@"; merge_state "$2" "$3" ;;
    watch-merge) need_branches "$@"; watch_merge "$2" "$3" ;;
    finish-merge) need_branches "$@"; finish_merge "$2" "$3" ;;
    adr-index) adr_index ;;
    tasks) tasks "${2:-}" ;;
    roadmap) roadmap ;;
    done) done_tasks ;;
    bootstrap) bootstrap ;;
    update) shift; update "$@" ;;
    accept-ok) accept_ok "${2:-}" ;;
    context-branch) context_branch ;;
    context-commit) shift; context_commit "$@" ;;
    *)
        # The header comment: from line 2 to the first line without "#".
        awk 'NR > 1 && !/^#/ { exit } NR > 1' "$SCRIPT" | sed 's/^# \{0,1\}//'
        exit 1
        ;;
esac
