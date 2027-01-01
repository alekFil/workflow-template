# Acceptance script: tips

Read while writing the acceptance script of `/lead` step 3. The core rules stay in
`.claude/skills/lead/SKILL.md`, «Acceptance rules».

- Calibrate each `[new]` check where similar behaviour exists: on the base (a menu
  opened by the mouse counts one menu) and on the last attempt of the agent, if
  there is one (the sandbox of a failed run). A check that passes only on the base
  may break only on a correct solution.
- No dates next to the day of the run: a fixed date in the past or a faked clock.
- Wait for a state by polling with a time limit, never by a fixed pause.
- Remove temporary files by an explicit path, never by a path built from variables.
- A check of a web page proves the page itself, not a response of the server: a dev
  server (Vite) answers 200 with `index.html` on any path, and a login screen may
  have the same title as the page behind it. Check an element that only the target
  page has. A cookie with `path=/api` is not in `context.cookies(BASE)` of
  Playwright: ask for the cookies of the URL under that path.
- A command that exits non-zero by design (usage, a refusal, an expected error): the
  check keeps its output and checks the output, never the exit code of a pipeline.
  With `set -o pipefail`, `cmd 2>&1 | grep -q text` fails on the code of `cmd` even
  when `grep` finds the text. A check that expects a refusal checks both the exit
  code and the text of the refusal.
