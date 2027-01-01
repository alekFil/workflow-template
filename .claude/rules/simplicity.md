# simplicity

A task solves a real case with the smallest change in the place of its cause. Two
failures look opposite and share a test: too much (a design for cases nobody had) and
a workaround (a small change in the wrong place). Both are stopped here.

## The `## Simplicity` section of a card

Every card answers six questions in a `## Simplicity` section, one line each:

1. **Case** – the real case the task solves: a date, a project, what broke. A
   request of the owner with its date is a case. No case – tell the owner; by the
   owner's choice the card gets `waits: a real case` and `blocks: nothing`.
2. **Minimum** – the smallest version that solves the case. It is the default. Each
   addition beyond it names a case of its own.
3. **Cost** – what the task adds: lines of code, commands, settings keys, files,
   rules, and a new notion the owner must learn.
4. **Cheaper** – what exists already: a mechanism of the workflow, plain practice of
   git or the hosting, text instead of code, a manual step instead of automation for
   a case rarer than once a week.
5. **Known limit** – what the version does not solve, for example the scale. The
   limit stays in this line, not solved in advance; a card appears when the limit is
   hit.
6. **Cause** – the cause of the case and the place where it lives. The change goes
   into that place.

## Stop signals

One signal stops the design. Show the owner the minimal change of the cause; the
rest goes to separate cards.

Too much:

- a new command, key or mechanism for a case that happened once;
- "for the future" or "for the scale" without a case;
- low-level commands instead of the standard tool (git plumbing instead of
  `git switch` and `git commit`);
- the owner asked «are we overcomplicating?»: the question is itself a stop.

A workaround:

- it treats a consequence and the cause stays;
- it bypasses a rule or a check: `--no-verify`, a rerun `a || a`, a weaker acceptance
  script, a skipped step of a skill;
- a special case in a shared place: a condition on a project or file name, a fixed
  path, a date;
- a second way that does the same job as a mechanism that exists;
- "temporary" without a card for the real change.

When the minimal change of the cause costs more than the workaround, the owner
chooses, and the card records the choice with its date. A temporary workaround goes
only with the owner's «yes» and a card for the real change.

## Who checks

The author of a design reads it as meant, so the check is a second reader: the fresh
agent of the second opinion in `/lead` and `/check-plan`. It names what is too much
and what is a workaround, with the minimal change of the cause.
