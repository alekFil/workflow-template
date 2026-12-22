# Install workflow-template – instructions for an AI agent

You are an agent, and the user asked you to install this template into their
directory. Follow this page only; `README.md` and the root `CLAUDE.md` are for people
and for the maintainer of this repository.

## 1. Find the scenario

Look at the directory where the user started you:

| What is there | Scenario |
| --- | --- |
| `.claude/workflow-template/manifest` | already installed: run `.claude/scripts/workflow.sh update`, stop here |
| `.claude/workflow.conf`, `.claude/skills/meta/` or `.claude/index.md`, no manifest | 3 – an older workflow |
| code, `CLAUDE.md`, own `.claude/skills/` – none of the above | 2 – an existing project |
| nothing, maybe not even `.git` | 1 – an empty directory |

## 2. Ask the user

Ask in one message; offer the default, do not take a default silently for the
branch model and the merge mode. Each answer is a variable of the command below.

| Variable | Question | Default |
| --- | --- | --- |
| `WT_PROFILE` | `project` (code and context here), `own-oss` or `contribution` (private context repository, code in `code/`) | `project` |
| `WT_NAME` | project name | directory name |
| `WT_REMOTE` | URL of `origin` | none |
| `WT_CODE_REPO` | devmeta: clone URL of the code repository or fork | none |
| `WT_UPSTREAM_REPO`, `WT_UPSTREAM_BRANCH` | `contribution`: the original repository, its branch | required, `main` |
| `WT_COMM_LANG`, `WT_CONTEXT_LANG`, `WT_CODE_LANG` | languages: chat, `.context/` and `docs/`, code comments | `English` |
| `WT_BRANCH_MODEL` | `trunk` (`main` + `feature/*`) or `dev` (+ `dev`, `hotfix/*`) | `trunk` |
| `WT_MERGE_MODE` | `local` (merge on this machine) or `pr` (pull requests) | `local` |
| `WT_HIDE_FILES` | `y`: hide the workflow files from git (`project` only) | `n` |
| `WT_HIDE_COMMITS` | `y`: no assistant attribution in commits | `n` |
| `WT_COMMIT` | `y`: commit the installation | `n` |
| `WT_DECISIONS_DIR` | folder of ADRs, relative to the project root | `docs/decisions` |
| `WT_PRODUCT_FILE` | product file, relative to the project root | `docs/product.md` |

Look for a documentation site generator in the project: `mkdocs.yml`,
`zensical.toml`, `docusaurus.config.*`, `book.toml`, `docs/conf.py`, `.vitepress/`,
`hugo.toml`, `_config.yml`, `antora-playbook.yml`, `.readthedocs.yaml`. If one is
there, files in `docs/` may go on the site: ask the user where ADRs and the product
file go, and pass both variables. With a site and without them, `install.sh --yes`
stops. A `docs/` folder without a generator is not a site: do not ask.
`contribution` has no ADRs and no product file; `own-oss` keeps ADRs in `code/` and
takes only `WT_PRODUCT_FILE`.

`.context/` may hold both: `.context/decisions` and `.context/product.md`. The
installer refuses `.git`, `.claude/`, `CLAUDE.md`, `WORKFLOW.md` and the workflow
places of `.context/`: `tasks`, `notes`, `history`, `discussions`, `blueprint.md`,
`status.md`. With `WT_HIDE_FILES=y` a place in `.context/` is hidden from git too.
In scenario 3 an old path to delete must not hold the place of ADRs or the product
file or lie inside it: the installer stops.

Scenario 3 keeps the values of `.claude/workflow.conf`; ask only for the keys it
lacks. Find the old files in the table of section 5 and propose their replacements
to the user; ask only about old files that the table does not name.

Scenario 3 and an update need a clean working tree. Before the installation ask the
user to finish or commit the current work.

## 3. Install

Scenarios 1 and 2, one command; values with spaces in quotes:

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/install.sh \
  | WT_NAME=my-project WT_BRANCH_MODEL=trunk WT_MERGE_MODE=local bash -s -- --yes
```

Scenario 3: the same command with `--take-over` and the old workflow paths to
delete. A path you do not list stays as a file of the project. If a folder holds a
skill or command the user called the project's own, list the old files one by one,
not the folder:

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/install.sh \
  | WT_NAME=my-project bash -s -- --take-over --yes .claude/commands .claude/skills/meta
```

The installer needs a clean working tree for `--take-over`. It creates
`feature/workflow-update-<date>` from the integration branch: `main`, or `dev` in
the `dev` branch model; `origin/<branch>` with `MERGE_MODE=pr`. It reads the old
workflow as the integration branch has it, and a task branch it started on is not
changed. The report names the base. A wrong value stops it before any change; the
error names the variable.

## 4. After the installation

All scenarios:

1. Fill the placeholders of `CLAUDE.md` and `.context/blueprint.md`
   (`{COMPONENT_1}`, `{MAIN_FLOW}`) from the code: stack, commands, components, the
   main flow. In `own-oss` and `contribution` the blueprint describes the code in
   `code/`.
2. Fill `docs/product.md` together with the user: purpose, users, non-goals.
3. Show the user the result and `WORKFLOW.md`.

Scenario 2 – the project's `CLAUDE.md` is kept. The template `CLAUDE.md` with the
values is `.claude/workflow-template/CLAUDE.md.installed`. Carry its sections into
the project `CLAUDE.md`, show the user the diff, save after the user agrees.

Scenario 3 – the template files replaced the project's copies on the update branch:

1. Show the user the commit of the update branch.
2. Move the facts about a dev stand or a production host from the old files into
   `.claude/stand.md`; its skeleton is `.claude/skills/run-script/skeleton/stand.md`.
3. Turn `.context/decisions.md` into ADRs in `DECISIONS_DIR` of
   `.claude/workflow.conf`, one file each (`.claude/rules/adr-discipline.md`); turn
   `.context/to-do.md` into task cards (`.claude/rules/artifacts.md`). Delete the old
   files after the user agrees.
4. Carry the project's own behavior of the old files by the table of section 5.
5. Compare `CLAUDE.md` with `.claude/workflow-template/CLAUDE.md.installed` as in
   scenario 2.
6. Commit on the update branch; the user merges it as any task branch.

## 5. Files of the older workflow

The workflow before the 2026-11 redesign (tag `v1`) has other files. The template
file replaces each one. The project's own behavior from an old file goes to
`.claude/rules/project-workflow.md` (workflow) or to its own file in
`.claude/rules/` (product, code, text). The template does not ship these files,
and an update does not touch them.

| `v1` file | Replacement in the template | Where the project's own goes |
| --- | --- | --- |
| `.claude/index.md` | `WORKFLOW.md` | `CLAUDE.md` |
| `.claude/commands/<name>.md` | `.claude/skills/<name>/SKILL.md` | `.claude/rules/project-workflow.md` |
| `.claude/commands/close.md`, `.claude/skills/meta/cc-close-task.md` | `.claude/skills/close/`; GitHub and GitLab: `MERGE_MODE=pr`, `HOSTING` | `.claude/rules/project-workflow.md` |
| `.claude/commands/go.md` | `.claude/skills/go/`: plan in the card, `/check-plan`, `/code-review` | `.claude/rules/project-workflow.md` |
| `.claude/commands/summary.md` | `.claude/skills/summary/`: `/report` → `/sync` → `/commit` → `/close` | `.claude/rules/project-workflow.md` |
| `.claude/skills/meta/cc-commit.md` | `.claude/skills/commit/` | `.claude/rules/project-workflow.md` |
| `.claude/skills/meta/cc-architect-sync.md` | `.claude/skills/sync/` | `.claude/rules/project-workflow.md` |
| `.claude/skills/meta/cc-code-polish.md` | `.claude/skills/polish/` | `.claude/rules/project-workflow.md` |
| `.claude/skills/meta/cc-retrospective.md` | `.claude/skills/retro/` | `.claude/rules/project-workflow.md` |
| `.claude/skills/meta/cc-status-report.md` | `.claude/skills/report/` | `.claude/rules/project-workflow.md` |
| `.claude/technical-text-style.md` | `.claude/rules/technical-text-style.md` | its own file in `.claude/rules/` |
| `.claude/writing-style.md` | `.claude/skills/writing-style/` | its own file in `.claude/rules/` |
| `.claude/skills/project/rules/dash-conventions.md` | `.claude/rules/text-conventions.md` | its own file in `.claude/rules/` |
| `.claude/skills/project/rules/markdown-conventions.md` | `.claude/rules/markdown-conventions.md` | its own file in `.claude/rules/` |
| `.claude/skills/project/rules/no-dead-code.md` | `.claude/rules/no-dead-code.md` | its own file in `.claude/rules/` |
| `.claude/skills/project/rules/<other>.md` | – | `.claude/rules/<other>.md` |
| `.context/plan.md` | `## Plan` of the task card | – |
| `.context/to-do.md` | task cards `.context/tasks/<slug>.md` | – |
| `.context/decisions.md` | ADR files in `DECISIONS_DIR` | – |
| `.context/status.md` | generated by `/report`, not in git | – |
| `.context/history/done.md` | `.claude/scripts/workflow.sh done` | – |

The installer removes `.context/status.md` from git; the file stays on disk.

`.context/history/done.md` stays in the project as the archive of the tasks closed
before the installation. Do not rewrite it. `workflow.sh done` shows only the tasks
closed after the installation: it reads the `Closes-Task:` trailer, and the old
commits do not have it.
