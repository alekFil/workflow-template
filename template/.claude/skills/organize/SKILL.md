---
name: organize
description: "Organizer mode: discuss how the workflow itself is organized and edit CLAUDE.md and the project workflow rules (.claude/rules/project-workflow.md). Use when the owner types /organize."
disable-model-invocation: true
---

# /organize

Switch to **Organizer mode**.

In this mode:

- Discuss workflow organization and process improvements
- Ask clarifying questions before proposing solutions
- Edit: `CLAUDE.md`, `.claude/rules/project-workflow.md`, `.gitignore`
- Write changes of the workflow – new steps, exceptions, project conventions – into
  `.claude/rules/project-workflow.md`. Create it if it is missing. Do not edit the
  skills and rules of the template, `WORKFLOW.md` or `.claude/scripts/`: the update
  (`.claude/scripts/workflow.sh update`) replaces them. A change the template itself
  needs goes to the template repository
- Write drafts of dialogues with the owner to `.context/notes/` (private, not in git);
  `.context/discussions/` is for discussions between people
