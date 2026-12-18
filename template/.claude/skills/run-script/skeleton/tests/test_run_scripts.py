"""Scripts of `run/`: control characters, syntax, the set of behaviour checks.

`run/run_linux.sh` is rewritten for every step and run by the owner on a machine with
Docker. The checks of `run/checks/` are not rewritten: every rehearsal runs them all.
A tab instead of `\\t` in a psql meta-command stopped a loop halfway once: bash syntax
was valid, `bash -n` does not see it.

Place: tests/unit/run/test_run_scripts.py (fix `parents[3]` if the depth differs).
"""

import re
import subprocess
from pathlib import Path

import pytest

RUN_DIR = Path(__file__).resolve().parents[3] / "run"
# control characters except the newline
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")
SCRIPTS = sorted(RUN_DIR.glob("**/*.sh"))
FILES = sorted([*SCRIPTS, *RUN_DIR.glob("sql/*.sql")])
CHECKS = sorted(RUN_DIR.glob("checks/*.sh"))
# names of helpers that assert (stop and project wrappers that call stop)
ASSERTS = r"\b(stop) \S"


def test_run_files_found() -> None:
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(RUN_DIR).as_posix())
def test_no_control_characters(path: Path) -> None:
    bad = [
        n
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if CONTROL.search(line)
    ]
    assert not bad, f"{path.name}: control characters in lines {bad}"


@pytest.mark.parametrize(
    "path", SCRIPTS, ids=lambda p: p.relative_to(RUN_DIR).as_posix()
)
def test_bash_syntax(path: Path) -> None:
    result = subprocess.run(["bash", "-n", path], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("path", CHECKS, ids=lambda p: p.name)
def test_check_header(path: Path) -> None:
    # checks_run takes only NN_*.sh: a file with another name would silently not run
    assert re.fullmatch(r"\d\d_[a-z0-9_]+\.sh", path.name)
    header = dict(
        re.findall(r"^# ([A-Z][\w-]*): (.+)$", path.read_text(encoding="utf-8"), re.M)
    )
    assert header.keys() >= {"Title", "ADR", "Since", "Mode"}
    assert re.fullmatch(r"next|v\d+\.\d+\.\d+", header["Since"])
    assert header["Mode"] in {"on", "off", "any"}


@pytest.mark.parametrize("path", CHECKS, ids=lambda p: p.name)
def test_check_can_fail(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert re.search(ASSERTS, text), "the check asserts nothing"
    assert not re.search(r"^\s*exit\b|^return\b", text, re.M), "exit before the end"


def test_checks_listed_in_readme() -> None:
    # a deleted check shows twice in the MR: the file and the list row
    readme = (RUN_DIR / "checks/README.md").read_text(encoding="utf-8")
    listed = re.findall(r"^\| `([^`]+\.sh)`", readme, re.M)
    assert listed == [p.name for p in CHECKS]


def test_rehearsal_runs_all_checks() -> None:
    # a rehearsal is recognized by the production state; other steps need no checks
    script = (RUN_DIR / "run_linux.sh").read_text(encoding="utf-8")
    if re.search(r"stand/prod\.sh", script):
        assert re.search(r"^checks_run$", script, re.M)
        assert re.search(r"^checks_verdict$", script, re.M)
