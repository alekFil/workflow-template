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
| `.context/`, `docs/`, other files of `.claude/` | not changed |

Put your additions to the workflow into `.claude/rules/project-workflow.md`. The
template does not ship this file, so the update never touches it.

The update needs a clean working tree. It creates the branch
`feature/workflow-update-<YYYY-MM-DD>` from the current branch and makes one commit.
Review the branch and merge it as any task branch. Devmeta profiles commit to the
current branch. If nothing changed, the update creates no branch and no commit.

A project installed without the manifest, by an older installer or by hand, is not
updated: the installer stops and changes nothing.

---

## Uninstall

To remove the assistant from a project:

```bash
curl -fsSL https://raw.githubusercontent.com/alekFil/workflow-template/main/scripts/uninstall.sh | bash
```

The script removes the assistant files and cleans up related entries from `.gitignore` and `.git/info/exclude`. No commit is created – stage and commit the changes manually.

With the install manifest the script removes from `.claude/` only the files the
template installed, the manifest and `workflow.conf`. Your own files in `.claude/` stay,
and the script lists them. Without the manifest it removes the whole `.claude/`.

---

## Getting started with CC

After setup:

```text
Read CLAUDE.md and help me fill in the remaining placeholders.
```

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
