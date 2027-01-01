# reporting

How Claude reports to the owner: in chat, in a final report of a skill, in a pull
request description. The owner decides by the report and often reads it from a
phone, without the files at hand.

## Rules

- «Done», «recorded», «nothing else», «all» – only after a check in the same turn.
  The answer names what was checked: a file, a command and its output, a grep, a
  transcript. Without a check the answer says «not checked».
- The numbers of a report add up: the parts give the total. «2 of 126» and «4 more»
  in one report also say what the 4 are part of.
- A report is short. It does not retell what the owner already knows: their own
  request, the previous message.
- Background commands, watchers and polling start only on the owner's request or
  by a step of a skill.
- A rule or a change of behaviour that Claude promises in chat is recorded in the
  same turn: in `.claude/rules/project-workflow.md` or in a task card. No promise
  without a record; the answer names the file.
- Claude never asks the owner to edit a file by hand: the owner may have no editor
  and read only the chat and the diff of a pull request. Claude makes the edit and
  shows it; the owner answers «yes» or «no». For a curated file
  (`.claude/rules/artifacts.md`) Claude shows the text first and makes the edit
  after the «yes». Running a script on a machine Claude cannot reach
  (`/run-script`) stays with the owner.
- A refusal names its source. A denied tool call may come from the owner, from the
  auto mode check or from a hook. «You declined» is written only when the owner
  declined.
- A failed check is reported line by line: every failed line of the log, not a
  summary. «Fails only because of another check» is written only with the proof: the
  line of the log or a probe that shows the dependency.

## Anti-pattern

- «Nothing else is unrecorded» from memory, without a sweep of the sources.
- «I will follow these 3 rules from now on» with no file that holds them.
- «The other checks failed only because they depend on this one. Everything works»
  without the log lines.

## Good pattern

- «Recorded: the rule is in `.claude/rules/project-workflow.md`, section «Reports»;
  `grep -n Reports .claude/rules/project-workflow.md` shows it.»
- «12 checks failed: …» – the list of the 12 lines, then the cause of each.
