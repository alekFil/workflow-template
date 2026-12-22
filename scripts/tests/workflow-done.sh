#!/bin/bash
# Checks that workflow.sh done finds "Closes-Task:" lines in any paragraph of a commit
# message and ignores mentions that are not such lines. A task closed in several commits
# shows once, in the newest of them.
# Usage: bash scripts/tests/workflow-done.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/wt-workflow-done-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.com
export GIT_AUTHOR_DATE="2026-12-01T12:00:00" GIT_COMMITTER_DATE="2026-12-01T12:00:00"

# workflow.sh runs git in the directory two levels above itself, so the copy goes into
# .claude/scripts/ of the test repository.
REPO="$TMP/repo"
git init -q -b main "$REPO"
mkdir -p "$REPO/.claude/scripts"
cp "$ROOT/.claude/scripts/workflow.sh" "$REPO/.claude/scripts/workflow.sh"

# commit <name> <message>: an empty commit, message kept verbatim (CRLF, trailing
# blanks); its short hash goes to H_<name>.
commit() {
    git -C "$REPO" commit -q --allow-empty --cleanup=verbatim -m "$2"
    eval "H_$1=$(git -C "$REPO" rev-parse --short HEAD)"
}

commit trailer "chore: close task alpha

Closes-Task: alpha
Milestone: mvp"
commit coauthor "chore: close task beta

Closes-Task: beta
Milestone: v2

Co-Authored-By: Someone <someone@example.com>"
commit no_milestone "chore: close task gamma

Why: a body paragraph.

Closes-Task: gamma

Co-Authored-By: Someone <someone@example.com>"
commit two "chore: close tasks delta and epsilon

Closes-Task: delta
Closes-Task: epsilon
Milestone: mvp"
commit crlf "$(printf 'chore: close task zeta\n\nCloses-Task: zeta  \r\nMilestone: mvp\r')"
commit milestone_only "docs: milestone only

Milestone: mvp"
commit milestone_prose "chore: close task eta

Closes-Task: eta
Milestone: trailer that workflow.sh done prints."
commit placeholder "docs: describe the trailer

Closes-Task: <slug>
Milestone: <value>"
commit indented "docs: indented lines

  Closes-Task: theta
- Closes-Task: iota
> Closes-Task: kappa"
commit inline "docs: mention

/close deletes the card with a Closes-Task: lambda trailer, see Closes-Task: mu."
commit spacing "chore: close tasks xi and omicron

Closes-Task:xi
Closes-Task:  omicron
Milestone:	mvp"
commit lowercase "docs: other case

closes-task: nu"
# A task closed again by a rerun: pi and sigma show only in the newer commits; the
# first pi commit is left without slugs and disappears, the shared commit keeps rho
# and its milestone.
commit pi1 "chore: close task pi

Closes-Task: pi
Milestone: mvp"
commit rhosigma "chore: close tasks rho and sigma

Closes-Task: rho
Closes-Task: sigma
Milestone: v2"
commit pi2 "chore: close task pi

Closes-Task: pi
Milestone: mvp"
commit sigma2 "chore: close task sigma

Closes-Task: sigma"
# A slug that starts another slug is a different task: tau and tau-2 both show.
commit tau "chore: close task tau

Closes-Task: tau"
commit tau2 "chore: close task tau-2

Closes-Task: tau-2"
# A repeated closing line with blanks and CRLF is the same task: upsilon shows once.
commit upsilon1 "chore: close task upsilon

Closes-Task: upsilon"
commit upsilon2 "$(printf 'chore: close task upsilon again\n\nCloses-Task:  upsilon  \r\n')"

# row <hash> <slugs> [<milestones>]: one line of the done output. Without a milestone
# the line ends with a space, as workflow.sh done prints it.
row() { printf '%s 2026-12-01 %s %s\n' "$1" "$2" "${3:-}"; }

# shellcheck disable=SC2154  # H_* are set by commit() through eval
EXPECTED=$(
    row "$H_upsilon2" upsilon
    row "$H_tau2" tau-2
    row "$H_tau" tau
    row "$H_sigma2" sigma
    row "$H_pi2" pi mvp
    row "$H_rhosigma" rho v2
    row "$H_spacing" xi,omicron mvp
    row "$H_milestone_prose" eta
    row "$H_crlf" zeta mvp
    row "$H_two" delta,epsilon mvp
    row "$H_no_milestone" gamma
    row "$H_coauthor" beta v2
    row "$H_trailer" alpha mvp
)

ACTUAL=$(bash "$REPO/.claude/scripts/workflow.sh" done)

if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "FAIL: workflow.sh done" >&2
    diff <(printf '%s\n' "$EXPECTED") <(printf '%s\n' "$ACTUAL") >&2 || true
    exit 1
fi

# An empty history prints nothing and does not fail.
git init -q -b main "$TMP/empty"
mkdir -p "$TMP/empty/.claude/scripts"
cp "$ROOT/.claude/scripts/workflow.sh" "$TMP/empty/.claude/scripts/workflow.sh"
git -C "$TMP/empty" commit -q --allow-empty -m "init"
if [ -n "$(bash "$TMP/empty/.claude/scripts/workflow.sh" done)" ]; then
    echo "FAIL: workflow.sh done in a history without closed tasks" >&2
    exit 1
fi

# Both layers ship the same workflow.sh.
if ! cmp -s "$ROOT/.claude/scripts/workflow.sh" "$ROOT/template/.claude/scripts/workflow.sh"; then
    echo "FAIL: .claude/scripts/workflow.sh and template/.claude/scripts/workflow.sh differ" >&2
    exit 1
fi

echo "workflow-done: OK"
