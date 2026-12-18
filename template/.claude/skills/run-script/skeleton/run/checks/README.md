# Behaviour checks

The directory holds checks of the application's behaviour on the dev stand. One file
checks one behaviour. Every rollout rehearsal runs all files: new ones and those of
earlier releases.

`checks_run` (`run/stand/checks.sh`) runs them from `run/run_linux.sh`, files `NN_*.sh`
in number order. A failed check does not stop the others; the schema check and the
rollback run after it. The run fails at the end.

## List

| File              | What it checks                     | Since |
| ----------------- | ---------------------------------- | ----- |
| `10_example.sh`   | example – replace with a real check | next  |

`next` – the behaviour is not on production yet. After the release gets its number,
`next` is replaced with it.

The test `tests/unit/run/test_run_scripts.py` compares this list with the files.

## How to add a check

1. Create `NN_<behaviour>.sh` in the branch of the feature.
2. Write the four-line header.
3. Create your own test data inside the check. Do not use data of other checks.
4. Return every stub and switch to its initial state before the end of the file.
5. Add a row to the list above.

```bash
# Title: what is checked and what is expected
# ADR: ADR-NNN
# Since: next
# Mode: any
```

`Mode` – a project switch the check needs (`on`, `off` or `any`); `checks_run` applies
it before the check. Delete the key from the header, the runner and the test if the
project has no such switch.

A condition that did not hold ends the check with `stop "received, expected"`. Do not
use `exit` in the file: a check counts only if the file runs to the end.

Inside `$(…)` bash turns `set -e` off: a failed command in a substitution does not stop
the check. End every call whose output is captured with `|| stop "…"`.

A check must be able to fail. For each condition name the broken behaviour it catches. A
`Since: next` check that would also pass on the production images checks nothing. Before
the stand run, a subagent without the context of the discussion compares new checks with
the source code.

## When to change or delete

A check changes or goes away only when a new decision cancels the behaviour. The ADR
number and the reason go into the commit body. A failed check is not a reason to change
it: find the cause in the code first.
