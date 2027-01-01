# CONTRIBUTION.md – How to work with this repo

Maintainer instructions.
Full context for CC – in `CLAUDE.md`.

---

## What's done here

`workflow-template` – a meta-repo: developing the workflow template for Claude Code.
The maintainer's task – improve the template, sync changes from working projects.

Two independent layers:

- **Maintainer** (root) – `CLAUDE.md`, `CONTRIBUTION.md`, `.context/`, `.claude/`, `scripts/`
- **Template** (`template/`) – everything that goes into a new project when deployed

---

## Typical work cycle

1. `/lead` – a request in plain words (`LEAD=auto`): card, second opinion, your
   «yes», runner or by hand, pull request.
2. By hand, without `/lead`:
   - `/next` – pick a task card from `.context/tasks/`
   - `/architect` – design, write the plan into the task card
   - `/dev` – implement the plan
   - `/commit` – commit changes
   - `/close` – push the task branch and open a pull request into `main`
3. The owner merges the pull request. Every merge into `main` is a release:
   `install.sh` takes the template from `main`

---

## Syncing, what not to touch, versioning

See `CLAUDE.md`, section «Maintaining this template».
