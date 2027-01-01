# Windows target: `run/run_win.sh` in Git Bash

Read by `/run-script`, step 6, when a step runs on the owner's Windows workstation.

- Bash from Git for Windows, started as `bash run/run_win.sh`. Not PowerShell, not WSL.
- Paths: use relative paths from the repo root; for Windows-native tools convert with
  `cygpath -w`. Do not hard-code `C:\…`.
- `python` (not `python3`); `py -3` if only the launcher exists. Check in preflight.
- Interactive TTY tools (`docker exec -it`, `psql` prompts) need `winpty`; prefer
  non-interactive forms (`-T`, `-c`, `-f`).
- Console encoding: set `PYTHONIOENCODING=utf-8` and `PYTHONUTF8=1` before Python;
  Cyrillic output otherwise breaks the log.
- Proxy and certificates: corporate proxy variables are inherited; a step that must
  bypass them sets `NO_PROXY` explicitly. Certificates – path from `.env`.
- Claude Code cannot read files on the Windows machine. The owner brings the result one
  of two ways: pastes the output (or its tail from the first `stop`) into the chat, or
  copies `run/run_win.log` into the project directory Claude Code can read. The script
  prints both options at the end. The log must therefore not contain secrets or personal
  data.
