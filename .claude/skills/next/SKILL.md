---
name: next
description: "Pick the next task card from the backlog and open it for discussion in Architect mode. Use when the owner types /next."
disable-model-invocation: true
argument-hint: "[head N | slug]"
---

# /next

Switch to **Architect mode** (`.claude/skills/architect/SKILL.md`).

Arguments:

- `head N` – show the first N open cards as a table (priority, slug, gist, milestone;
  the milestone – from `.claude/scripts/workflow.sh roadmap`) and recommend which
  one to take; cards with equal priority at the border are all shown. Then go on
  with step 2.
- `slug` – open that card for discussion at once, skipping steps 1–3.
- none – steps 1–4.

1. Run `.claude/scripts/workflow.sh tasks`.
2. If a card is `in-progress` – suggest continuing it.
3. Otherwise suggest the first `next` card by priority: show its title and
   description, and ask whether to discuss it.
4. If there are no open cards – say so and ask what to work on.
