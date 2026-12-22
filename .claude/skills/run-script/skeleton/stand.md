# Project: dev stand and production state

Facts that `/run-script` and `/rehearsal` leave to the project. Read before writing
`run/run_<os>.sh`. Fill in every TODO; a rehearsal on a guessed state is a feature test.
The template does not ship this file: it belongs to the project.

## Machines

| Machine         | OS    | Script             | Who runs it | Claude Code reads the log |
| --------------- | ----- | ------------------ | ----------- | ------------------------- |
| TODO: dev stand | Linux | `run/run_linux.sh` | owner       | TODO: path on a shared FS |

## Dev stand

- Where the repository lives on the stand: TODO.
- Compose files and what each starts: TODO (application, workers, models, stubs).
- Shared infrastructure the script does not start or stop: TODO (database, cache,
  broker).
- Images: how the branch image is built and tagged `branch-<sha>`; how production
  versions of other services are pinned (compose override in a `mktemp -d` directory).
- The trap stops: TODO.

## `.env` on the stand

Preflight checks:

- TODO: `.env` equals the reference copy;
- TODO: keys the run relies on;
- empty: TODO – every outward-facing setting (chats, callbacks, mail, cache resets).

## Production access

What `/lead` uses to read production during an incident (`/lead`, «Incident on
production»):

- Production host and how to connect: TODO (SSH alias, user).
- Read-only database role: TODO, or «none» – then every query on production needs the
  owner's «yes».
- Logs and the status of services: TODO (commands that read only).

## Production state (for rehearsals)

The same state as code – `run/stand/prod.sh`. Both change together, after a rollout to
production.

As of YYYY-MM-DD:

| What           | Value                                    |
| -------------- | ---------------------------------------- |
| Application    | TODO: image and version, schema revision |
| Other services | TODO                                     |
| Configuration  | TODO: which SQL files, in which order    |
| Schedules      | TODO: on and off on production           |

Known limitations recorded in ADRs – behaviour production has and accepts: TODO.

## Test cases and their path

| Cases | Clients / data | Valid on                                                                                                    |
| ----- | -------------- | ----------------------------------------------------------------------------------------------------------- |
| TODO  | TODO           | TODO: which production path; cases of an older path give errors that are known limitations, not regressions |
