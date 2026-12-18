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

Scenario 3 keeps the values of `.claude/workflow.conf`; ask only for the keys it
lacks. Also ask which old skills and commands are the project's own: they stay.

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

The installer needs a clean working tree for `--take-over` and commits on
`feature/workflow-update-<date>`. A wrong value stops it before any change; the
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
3. Turn `.context/decisions.md` into ADRs in `docs/decisions/`, one file each
   (`.claude/rules/adr-discipline.md`); turn `.context/to-do.md` into task cards
   (`.claude/rules/artifacts.md`). Delete the old files after the user agrees.
4. Compare `CLAUDE.md` with `.claude/workflow-template/CLAUDE.md.installed` as in
   scenario 2.
5. Commit on the update branch; the user merges it as any task branch.
