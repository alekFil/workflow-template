# workflow-template – Setup guide

This template brings Claude Code workflow structure to your new project.

---

## Prerequisites

### Claude Code

If Claude Code is not yet installed:

1. Install [Node.js](https://nodejs.org) (LTS)
2. Install Claude Code:

   ```bash
   npm install -g @anthropic-ai/claude-code
   ```

3. Authorize – run `claude` and follow the instructions
4. Verify: `claude --version`

### Git

With `RUNNER_ISOLATION=docker` the runner (`.claude/scripts/runner.py`) needs git 2.41
or newer on the host. An older git takes the attributes of the branch of the agent,
and they may run filters of your git config. The runner then works on and puts a
warning into `notes`. Check: `git --version`.

---

## Install via curl

```bash
mkdir my-project && cd my-project
git init
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/install.sh | bash
```

The script asks for the profile, the project name, the remote URL, the languages,
the branch model and the merge mode, downloads the template and optionally creates
an initial commit.

An AI agent installs the template by [INSTALL.md](INSTALL.md): give it the link to
this repository.

### Install without questions

`install.sh --yes` takes the answers from environment variables; a missing variable
takes the default. Without `.git`, `--yes` runs `git init` itself with the branch
`main`; inside another repository it stops instead. A wrong value
stops the installer before any change, and the error names the variable.

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/install.sh \
  | WT_NAME=my-project WT_MERGE_MODE=pr bash -s -- --yes
```

| Variable | Question | Default |
| --- | --- | --- |
| `WT_PROFILE` | profile: `project`, `own-oss`, `contribution` | `project` |
| `WT_NAME` | project name | directory name |
| `WT_REMOTE` | URL of `origin` | no remote |
| `WT_CODE_REPO` | devmeta: clone URL of the code repository or fork | empty |
| `WT_UPSTREAM_REPO` | `contribution`: the original repository | required |
| `WT_UPSTREAM_BRANCH` | `contribution`: its default branch | `main` |
| `WT_COMM_LANG`, `WT_CONTEXT_LANG`, `WT_CODE_LANG` | languages | `English` |
| `WT_HIDE_FILES` | hide the workflow files (`y`/`n`, `project` only) | `n` |
| `WT_HIDE_COMMITS` | hide the assistant from commits (`y`/`n`) | `n` |
| `WT_COMMIT` | initial commit (`y`/`n`) | `n` |
| `WT_BRANCH_MODEL` | `trunk` or `dev` | `trunk` |
| `WT_MERGE_MODE` | `local` or `pr` | `local` |
| `WT_DECISIONS_DIR` | folder of ADRs, relative to the project root | `docs/decisions` |
| `WT_PRODUCT_FILE` | product file, relative to the project root | `docs/product.md` |

The `contribution` profile always uses `trunk` and `pr`.

`WT_DECISIONS_DIR` and `WT_PRODUCT_FILE` set `DECISIONS_DIR` and `PRODUCT_FILE` of
`.claude/workflow.conf`; the ADR index and the product file of the template go to
these paths. An absolute path, a path with `..` and a path outside the project stop
the installer. So do `.git`, `.claude/`, `CLAUDE.md`, `WORKFLOW.md` and the workflow
places of `.context/`: `tasks`, `notes`, `history`, `discussions`, `blueprint.md`,
`status.md`. Other paths in `.context/` are allowed, for example
`.context/decisions` and `.context/product.md`; with hidden workflow files they are
hidden from git too. `own-oss` takes only `WT_PRODUCT_FILE`: its ADRs live in
`code/`. `contribution` has neither.

A project with a documentation site generator (`mkdocs.yml`, `zensical.toml`,
`docusaurus.config.*`, `book.toml`, `docs/conf.py`, `.vitepress/`, `hugo.toml` and
others) may publish `docs/`. If neither the variables nor `.claude/workflow.conf`
set the two paths, the installer asks for them with the defaults `docs/decisions`
and `docs/product.md`; with `--yes` it stops before any change. Without a generator
the defaults apply without a question.

### Install into an existing project

The installer keeps the files the project already has: `CLAUDE.md`, the files in
`.context/`, the ADR folder and the product file; it adds only the missing ones. The
template `CLAUDE.md` with your values goes to
`.claude/workflow-template/CLAUDE.md.installed`: carry what you need into your
`CLAUDE.md`. `WORKFLOW.md` and the template files in `.claude/` are written over.
Your `.claude/settings.json` keeps its keys: the installer adds the handoff hook and
`autoCompactWindow`, if the key is missing (`WORKFLOW.md`, "Handoff after
compaction").

### Install another version

By default the template comes from `main`. `WT_REF` selects another branch or tag,
`WT_SOURCE` installs from a local clone without downloading:

```bash
# from another branch or tag (take install.sh from the same ref)
REF=feature/my-task
curl -fsSL "https://raw.githubusercontent.com/alekFil/workflow-template/$REF/scripts/install.sh" | WT_REF="$REF" bash

# from a local clone, e.g. to test changes before push
WT_SOURCE=~/projects/workflow-template bash ~/projects/workflow-template/scripts/install.sh
```

---

## Update

Run the same installer in a project that has the workflow. Since this version, the
installer writes the install manifest `.claude/workflow-template/manifest`. With the
manifest, the installer updates the workflow:

```bash
.claude/scripts/workflow.sh update        # asks about your changed files
.claude/scripts/workflow.sh update --yes  # default answers, no questions
```

`workflow.sh update` runs `install.sh` of `main`. `WT_REF` and `WT_SOURCE` work as for
the installation. Without `workflow.sh`, run `install.sh` directly; pass `--yes` with
`bash -s -- --yes`.

The template is the reference: the update replaces whole files.

| What | Update |
| --- | --- |
| `WORKFLOW.md`, `.claude/skills/`, `.claude/rules/`, `.claude/scripts/`, `.claude/runner/` | replaced by the new version; files the template removed are deleted |
| A template file you changed after the installation | the update asks: keep yours or take the new one. The default is keep |
| `CLAUDE.md` | not changed; the update prints the diff of the template `CLAUDE.md` |
| `.claude/workflow.conf` | your values stay; for a new key the update asks, the default is the template value |
| `.gitignore` | the template block is updated in place |
| `.claude/settings.json` | your keys stay; the update adds the handoff hook and `autoCompactWindow`, if the key is missing; no file – the update creates it |
| `.context/`, `docs/`, other files of `.claude/` | not changed |

Put your additions to the workflow into `.claude/rules/project-workflow.md`. The
template does not ship this file, so the update never touches it.

The update needs a clean working tree. It creates the branch
`feature/workflow-update-<YYYY-MM-DD>` from the integration branch and makes one
commit. The integration branch is `main`, or `dev` in the `dev` branch model when
`dev` exists; with `MERGE_MODE=pr` and `origin` the base is `origin/<branch>` after
`git fetch`. The installer reads the workflow files as the base has them; a task
branch it started on is not changed, and the report names the base. Without the
integration branch the base is the current branch. If the base tracks a file that
is ignored and present here, the installer stops before any change: move the file
away first. Review the branch and merge it as any task branch. Devmeta profiles
commit to the current branch. If nothing changed, the update creates no branch and
no commit. A missing handoff hook or `autoCompactWindow` in `.claude/settings.json`
is a change. If `.claude/settings.json` is a symlink or not JSON, or `python3` is
missing, the file stays, and the report asks you to add the hook by hand
(`WORKFLOW.md`, "Handoff after compaction").

A project installed without the manifest, by an older installer or by hand, is not
updated: the installer stops, changes nothing and names `--take-over`.

### Take over an older workflow

`--take-over` brings a project with an older workflow without the manifest
(`.claude/workflow.conf`, `.claude/skills/meta/` or `.claude/index.md`) to the
template:

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/install.sh \
  | bash -s -- --take-over --yes .claude/commands .claude/skills/meta
```

- Every template file the project already has is replaced by the template version.
- The paths of the arguments are deleted. A path outside the project, a missing path,
  a path that holds `.claude/workflow.conf`, or a path that holds the place of ADRs
  or the product file or lies inside it stops the installer before any change.
- Files that are neither template files nor arguments stay as project files.
- `CLAUDE.md`, the files in `.context/`, the ADR folder and the product file stay;
  missing ones are added.
- The values of `.claude/workflow.conf` stay. A key it lacks comes from the `WT_*`
  variable, else the default; without `--yes` the installer asks for it, for the
  project name and for the languages. `DECISIONS_DIR` and `PRODUCT_FILE` follow the
  rule of the documentation site above.
- `.context/status.md` of the old workflow leaves git and stays on disk.
- `.claude/settings.json` gets the handoff hook and `autoCompactWindow`, as in the
  update.
- Git as for the update: a clean tree, the branch
  `feature/workflow-update-<YYYY-MM-DD>` from the integration branch, one commit.
  Workflow files hidden from git get no commit; the deleted paths are copied to
  `.claude/workflow-template/taken-over/`.
- After the take-over the project has the manifest and gets the usual update. A
  project with the manifest refuses `--take-over`.

---

## Uninstall

To remove the assistant from a project:

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/uninstall.sh | bash
```

The script removes the assistant files and cleans up related entries from `.gitignore` and `.git/info/exclude`. No commit is created – stage and commit the changes manually.

Before it deletes anything, the script lists what it removes and asks to confirm. The
list holds `CLAUDE.md` and `.context/` also when the project had them before the
installation.

ADRs and the product file stay at the places of `.claude/workflow.conf`. If they lie
in `.context/`, the script removes the rest of `.context/` around them. A second run
without `.claude/workflow.conf` keeps a `.context/` that has no workflow places.

With the install manifest the script removes from `.claude/` only the files the
template installed, the manifest and `workflow.conf`. Your own files in `.claude/` stay,
and the script lists them. Without the manifest it removes the whole `.claude/`.

`.claude/settings.json` that the installer created and nobody changed is removed.
From any other `.claude/settings.json` the script removes the handoff hook and
`autoCompactWindow`, if the installer added the key and the value is still 400 000;
your keys stay. A project installed before the manifest recorded the key keeps
`autoCompactWindow`. A symlink, a file that is not JSON or a missing `python3` leave
the file as is: remove the hook by hand.

---

## Getting started with CC

After setup:

```text
Fill in the placeholders of CLAUDE.md and .context/blueprint.md from the code of the project.
```

In the `own-oss` and `contribution` profiles the blueprint describes the code in
`code/`.

---

## What the template includes

The file tree and the commands – [README.md](README.md#what-you-get) and
`WORKFLOW.md`, installed into your project.

### Profiles

| Profile | Run the installer in | Result |
| --- | --- | --- |
| `project` | your project repository | code and workflow context in one repository |
| `own-oss` | a new private repository (`my-project-devmeta`) | context here, your public repository cloned into `code/` |
| `contribution` | a new private repository (`lib-devmeta`) | context here, your fork cloned into `code/`, pull requests go upstream |

On a new machine, clone the devmeta repository and run:

```bash
.claude/scripts/workflow.sh bootstrap
```

---

## Want to improve the template?

Work directly in this repo – it has its own `CLAUDE.md` with maintainer instructions.
See `CONTRIBUTION.md` for details.
