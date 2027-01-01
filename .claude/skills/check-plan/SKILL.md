---
name: check-plan
description: "Second opinion on the plan of a task card: a fresh read-only agent checks the plan against its sources, the session verifies each finding. Use when the owner types /check-plan or asks to recheck a plan; /go runs it after writing the plan."
argument-hint: "[slug]"
---

# /check-plan

Check the `## Plan` of a task card with an unanchored second reader. Settings –
`.claude/workflow.conf`; card rules – `.claude/rules/artifacts.md`; plan format –
`.claude/skills/architect/SKILL.md`.

$ARGUMENTS

## Why a fresh agent

The session that wrote the plan reads it as it meant it. A fresh agent knows only
the card and the sources, so it sees what the plan actually says. Claude Code has
no built-in plan review: plan mode and the `Plan` agent write plans, `/code-review`
reviews code and runs as a fork that sees the whole conversation.

## Algorithm

### 1. Find the card

`$ARGUMENTS` – a slug; none – the current task card. No card or no `## Plan` –
report it and stop.

### 2. Start the reviewer

Start one agent with the `Agent` tool: `subagent_type: general-purpose`, never
`fork`. It reads files and runs read-only commands; it edits nothing.

The prompt holds paths, not conclusions:

- the card path;
- the documents the card names;
- `PRODUCT_FILE` and the ADR index `<DECISIONS_DIR>/README.md`, unless the setting is
  `none`;
- `CLAUDE.md` and `.claude/rules/`; in devmeta profiles also the rules of the code
  repository (`code/CLAUDE.md`, `CONTRIBUTING`);
- the files of `### Files` – existing ones to read, new ones to check the place.

Do not pass the discussion, the reasons behind the plan or your opinion of it.

The reviewer checks, and quotes file and line for each finding:

1. Contradiction with a document the card names, an accepted ADR, or the product
   boundary and non-goals in `PRODUCT_FILE`.
2. A file the work needs but `### Files` misses; a listed file that does not exist or
   is not touched by any step.
3. A step that cannot be done as written: a wrong name of a table, function,
   section or command.
4. A `### Verification` item that cannot run, or that passes on the mistake it should
   catch.
5. A rule of `CLAUDE.md` or `.claude/rules/` the plan breaks: required tests,
   access checks, error paths, repeated or interrupted actions.
6. The plan touches more than three components – a split candidate.
7. Too much or a workaround by `.claude/rules/simplicity.md`: a step without a case,
   a fix away from the cause. The finding names the minimal change of the cause.

The reviewer returns a list: number, check item, quote, what is wrong, a proposed
fix. An empty list is a valid answer.

### 3. Verify each finding

The reviewer can be wrong. Open the quoted place for every finding and mark it:

- **confirmed** – the plan is wrong; keep the proposed fix or write a better one;
- **rejected** – the reviewer misread; one sentence why.

### 4. Report and apply

In the communication language (`CLAUDE.md` → Language), by
`.claude/rules/technical-text-style.md` when the language is Russian: a table
"finding – verdict – plan change".

- Called by the owner: wait for agreement, then edit the plan.
- Called by `/go`: edit the plan at once with the confirmed fixes and list them in
  the `/go` report under "Decided without you". A confirmed finding that hits a hard
  stop of `/go` (an accepted ADR, the product boundary) stops the chain.

The edited plan is committed with the plan: `docs: plan <slug>`.

## Constraints

- One reviewer per run. No second round unless the owner asks.
- The reviewer is never a fork: it must not inherit the conversation.
- Do not write code, ADRs or new cards here.
