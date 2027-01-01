#!/bin/bash
# Maintainer tool, not part of template/: unmarked findings in task cards.
#
#   scripts/findings.sh          all cards in .context/tasks/
#   scripts/findings.sh <slug>   one card, before /close
#
# A finding is a top-level list item of the section "## Находки" or "## Findings".
# It is marked when its text (continuation lines included) holds "→ <slug>",
# "отклонено:" or "rejected:". Prints one line per unmarked finding and the count.
# Exit code: 0 – no unmarked findings, 1 – some, 2 – usage error.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
TASKS="$ROOT/.context/tasks"

if [ $# -gt 1 ]; then
    echo "Usage: scripts/findings.sh [<slug>]"
    exit 2
fi
if [ $# -eq 1 ]; then
    files=("$TASKS/$1.md")
    if [ ! -f "${files[0]}" ]; then
        echo "No card $1 in .context/tasks/."
        exit 2
    fi
else
    shopt -s nullglob
    files=("$TASKS"/*.md)
fi

count=0
for f in "${files[@]}"; do
    out=$(awk -v file="${f#"$ROOT"/}" '
        function flush() {
            if (start && text !~ /→ *`?[a-z0-9-]+|отклонено:|rejected:/)
                printf "%s:%d: %s\n", file, start, first
            start = 0; text = ""
        }
        /^[ \t]*```/ { fence = !fence }
        fence { next }
        /^## / {
            flush()
            inside = ($0 ~ /^## (Находки|Findings)[ \t]*$/)
            next
        }
        !inside { next }
        /^(- |\* |[0-9]+\. )/ { flush(); start = NR; first = $0; text = $0; next }
        start { text = text " " $0 }
        END { flush() }' "$f")
    if [ -n "$out" ]; then
        echo "$out"
        count=$((count + $(printf '%s\n' "$out" | wc -l)))
    fi
done

echo "Unmarked findings: $count"
[ "$count" -eq 0 ]
