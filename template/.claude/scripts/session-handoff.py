#!/usr/bin/env python3
"""SessionStart hook: give the session the leader's handoff file after compaction.

Hook mode (no arguments): Claude Code runs it with the event JSON on stdin. For the
sources "compact" and "clear" it prints the additional context: the
"Communication:" line of the project CLAUDE.md, then the text of
.context/notes/handoff.md, at most MAX_CHARS characters in total. Without the
handoff file, for other sources and on any error it prints nothing. The exit code
is always 0: a hook must never break the session start.

Settings mode, for the installer:

    session-handoff.py --settings <path> [--hide-commits]

adds the hook and "autoCompactWindow" to the settings file. A missing file is
created; with --hide-commits it also hides the assistant from commits. The keys of
an existing file stay: the hook is added if no SessionStart hook runs this script,
"autoCompactWindow" only if the key is missing. The file is written only when it
changes. It prints what it added, one per line: "hook", "autoCompactWindow". Exit
code 1: the file is not a JSON object of the expected shape, nothing is changed and
nothing is printed.
"""

import json
import os
import sys
from pathlib import Path

SOURCES = ("compact", "clear")
HANDOFF = Path(".context/notes/handoff.md")
MAX_CHARS = 10_000
# The session that sees the mark repairs the file: no other check watches its size.
CUT_MARK = (
    "\n[handoff truncated: .context/notes/handoff.md is over the limit and its end is"
    " lost. Read the whole file and rewrite it as the current state only, by /lead,"
    " section \"Handoff\".]"
)

SCRIPT = ".claude/scripts/session-handoff.py"
COMPACT_WINDOW = 400_000
# The command skips a missing script (after uninstall.sh) and never fails the session.
HOOK_ENTRY = {
    "matcher": "|".join(SOURCES),
    "hooks": [
        {
            "type": "command",
            "command": f'f="$CLAUDE_PROJECT_DIR/{SCRIPT}"; [ -f "$f" ] && python3 "$f" || true',
        }
    ],
}
NO_ATTRIBUTION = {"commit": "", "pr": ""}


def project_dir(event):
    """The project root: CLAUDE_PROJECT_DIR, then the cwd of the event."""
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd())


def language_line(root):
    """The first line of CLAUDE.md that names the communication language, or None."""
    try:
        with open(root / "CLAUDE.md", encoding="utf-8", errors="replace") as f:
            for line in f:
                if "Communication:" in line:
                    return line.strip()
    except OSError:
        pass
    return None


def context(event):
    """The additional context for the event, or None when there is nothing to add."""
    if event.get("source") not in SOURCES:
        return None
    root = project_dir(event)
    try:
        with open(root / HANDOFF, encoding="utf-8", errors="replace") as f:
            handoff = f.read(MAX_CHARS + 1)
    except OSError:
        return None
    if not handoff.strip():
        return None
    line = language_line(root)
    text = f"{line}\n{handoff}" if line else handoff
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - len(CUT_MARK)] + CUT_MARK
    return text


def hook():
    try:
        event = json.loads(sys.stdin.read() or "{}")
        text = context(event) if isinstance(event, dict) else None
        if text:
            output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
            sys.stdout.write(json.dumps(output) + "\n")
    except Exception:  # noqa: BLE001 – a hook never fails the session
        pass
    return 0


def merged(data):
    """`data` with the hook and the threshold, and the list of what was added; None
    when the shape of `data` is unexpected."""
    if not isinstance(data, dict):
        return None
    add_window = "autoCompactWindow" not in data
    if add_window:
        data["autoCompactWindow"] = COMPACT_WINDOW
    hooks = data.setdefault("hooks", {})
    entries = hooks.setdefault("SessionStart", []) if isinstance(hooks, dict) else None
    if not isinstance(entries, list):
        return None
    has_hook = any(
        isinstance(hook, dict) and SCRIPT in str(hook.get("command", ""))
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list)
        for hook in entry["hooks"]
    )
    if not has_hook:
        entries.append(json.loads(json.dumps(HOOK_ENTRY)))
    added = [part for part, done in (("hook", not has_hook), ("autoCompactWindow", add_window)) if done]
    return data, added


def install_settings(path, hide_commits):
    path = Path(path)
    exists = path.exists()
    try:
        old = json.loads(path.read_text(encoding="utf-8")) if exists else None
    except (OSError, ValueError):
        return 1
    if not exists:
        result = merged({"attribution": dict(NO_ATTRIBUTION)} if hide_commits else {})
    else:
        result = merged(json.loads(json.dumps(old)))
    if result is None:
        return 1
    new, added = result
    if exists and new == old:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    for part in added:
        print(part)
    return 0


def main(argv):
    if not argv:
        return hook()
    if argv[0] == "--settings" and len(argv) in (2, 3) and argv[2:] in ([], ["--hide-commits"]):
        return install_settings(argv[1], hide_commits=len(argv) == 3)
    sys.stderr.write("usage: session-handoff.py [--settings <path> [--hide-commits]]\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
