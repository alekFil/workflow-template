---
name: roadmap
description: "Show the whole queue of task cards by milestone with dependencies and order, and groom it with the owner card by card. Only on the owner's explicit /roadmap."
disable-model-invocation: true
argument-hint: "[note]"
---

# /roadmap

Settings – `.claude/workflow.conf`. Card format and optional fields –
`.claude/rules/artifacts.md`. Branches – `.claude/rules/branching.md`.

$ARGUMENTS

Shows the whole path ahead – every open card, its state and the order in which the
cards can really be done – and grooms the queue together with the owner: close what
is obsolete, merge what overlaps, split what is too big, reorder, compress cards
that have grown into documents, place cards into milestones.

`/next` looks at one card and goes into architecture. `/retro` looks back.
`/roadmap` looks forward at the whole queue and edits only task cards (plus,
sometimes, one discussion file).

The roadmap is generated from the cards (`workflow.sh roadmap`), the way the ADR
index is generated from ADRs. There is no `roadmap.md`: a separate list would repeat
the cards, drift from them and conflict between parallel branches.

## Algorithm

### 1. Branch

Grooming edits many cards at once. Edits go where task cards are committed outside
a task:

- `MERGE_MODE=pr` with `CODE_DIR=.` – the context branch
  (`.claude/rules/branching.md`, «No direct commits in `pr`»). Edit the cards on any
  branch: `/commit` puts them there by `workflow.sh context-commit`, also from a task
  branch, which stays checked out. An edit of a card that has an open task branch
  goes to that branch: `/commit` asks the owner.
- `MERGE_MODE=local` with `CODE_DIR=.` – the integration branch. On a task branch
  (`feature/*`, `hotfix/*`, a card's `branch:`) show the map (steps 2–3) only and say
  that edits wait for the integration branch: a task branch touches only its own
  card. Otherwise switch to the integration branch before step 6.
- Devmeta profiles – `main` of the context repository.

### 2. Gather inputs

Read:

- `.claude/scripts/workflow.sh roadmap` – open cards by milestone, with `depends`,
  `waits`, `blocks`; then every open card itself
- `.claude/scripts/workflow.sh tasks --all` – rejected cards, so a closed idea is not
  proposed again
- `.claude/scripts/workflow.sh done` – the newest part, to catch cards closed in fact
- `.context/status.md`, if it is fresh – what is actually done
- `.context/discussions/` – files of the last days (by date in the name), for
  decisions that changed a card and never reached it
- `git log --oneline` of the code repository for the last weeks – commits that did
  the work of an open card
- `PRODUCT_FILE`, section `## Milestones`, if present – the direction of each
  milestone
- `.context/blueprint.md` – only if a card's place in the architecture is unclear

Check the waiting cards first: a card that waits for an external event and holds our
own work is a proposal "Split".

### 3. Show the map

Output in the conversation – no file. One row per open card, one table per
milestone in the order of `workflow.sh roadmap`, cards without a milestone last:

```markdown
## Path ahead – 2026-12-12

### v2 – new storage

| Task | Gist | Where the work is | State | Depends on | Blocks |
| --- | --- | --- | --- | --- | --- |
| `customer-call` | agree on the scope | the customer | waits for a card | `call-prep` | the core plan |

### Order

1. `call-prep` – why first
2. …

### Observations

- what stands out: obsolete, overlapping, too big, overgrown
```

- "Task" – the card slug.
- "Gist" – one phrase in your own words, not the whole title.
- "Where the work is" – here (Claude), the owner, an external party (who), another
  session or repository.
- "State" – ready, in progress, waits for another card, waits for something external
  (whom), partly done, looks done (with the commit).
- "Blocks" – for a card that waits: what work the wait holds, or "nothing". A state
  "waits for …" is never written without this column. A wait that blocks nothing does
  not worry the owner.
- "Order" – by dependencies and deadlines, not by `priority`. A cycle in `depends` –
  an observation.
- Text in the communication language (`CLAUDE.md` → Language), by
  `.claude/rules/technical-text-style.md` when the language is Russian.

### 4. Propose changes

After the map – a list of proposals, each with its consequence, not with internal
mechanics: what the owner and the users get, what happens to the volume of work,
which other cards it touches. Kinds:

| Kind          | When                                                                 |
| ------------- | -------------------------------------------------------------------- |
| **Close**     | obsolete, covered by another card, the decision was cancelled        |
| **Done**      | the work is already merged, the card stayed                          |
| **Merge**     | two cards about one thing                                            |
| **Split**     | the card pulls more than one task, or a waiting card holds work      |
| **Reorder**   | `priority` differs from the real order                               |
| **Milestone** | put the card into a milestone, move it, take it out                  |
| **Link**      | a dependency or a wait is not recorded: `depends`, `waits`, `blocks` |
| **Compress**  | the card is longer than ~30 lines without a plan                     |

Disagree where the queue looks wrong – the owner asks for objections, not agreement.

### 5. Discuss

The owner confirms, rejects or changes each proposal separately – never in bulk.
New proposals born in the conversation are fine; record them the same way.

### 6. Apply

Only confirmed changes, only in the place of step 1:

- Slugs never change: a slug is the branch name and the value of `Task:` and
  `Closes-Task:` trailers. A split creates new cards with new slugs (`/task` format).
- **Close** – `status: rejected` and a `## Reason` section with the date and the
  reason in one or two sentences. The card stays, so the idea is not proposed again.
- **Merge** – one card keeps its slug and takes the content of the other; the other
  gets `status: rejected` and `## Reason`: "merged into `<slug>`".
- **Done** – delete the card. The commit that deletes it carries the trailer
  `Closes-Task: <slug>` (and `Milestone:` if the card had one), so
  `workflow.sh done` lists it. Name the trailers in the step 8 message.
- **Reorder** – change `priority`; the numbers of untouched cards stay.
- **Milestone**, **Link** – frontmatter fields only.
- **Compress** – details move to a discussion: an existing one if the card already
  links it, otherwise the grooming discussion of step 7. The card keeps a link to
  it. Every removed line must land somewhere.
- A card that starts or stops waiting gets or loses `waits` and `blocks` together.

The direction of a milestone (two or three lines) lives in `PRODUCT_FILE`, section
`## Milestones`. Only the owner decides that file: show the text and write it only
after the owner's «yes» to it.

### 7. Write a discussion – only for a large grooming

If at least two cards were closed or merged, write
`.context/discussions/YYYY-MM-DD-roadmap.md`: the map before, each decision with its
reason, the order after. Otherwise the reasons in `## Reason` and in the commit are
enough.

### 8. Finish

Print:

```text
Queue updated → .context/tasks/. Commit? (/commit)
```

If cards were deleted as done, add the trailers the commit must carry. Do not
commit, do not start `/next` – text suggestion only.

## Constraints

- No plan, no ADR, no code – grooming changes the queue, not the decisions
- Edits only in task cards, the discussion of step 7 and, after the owner's «yes»
  to the shown text, `## Milestones` of `PRODUCT_FILE`; `status.md` is left to
  `/report`
- Each change – confirmed individually
- Slugs are never renamed or reused
