#!/usr/bin/env python3
"""Checks .claude/scripts/runner.py with a fake claude and a fake gh.

No network, no subscription usage. Usage: python3 scripts/tests/test_runner.py
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SLUG = "add-greeting"
BRANCH = f"feature/{SLUG}"
CARD = f".context/tasks/{SLUG}.md"
ACCEPT = f".context/tasks/{SLUG}.accept.sh"
CARD_TEXT = f"""---
title: "Add a greeting"
status: next
priority: 1
---

# Add a greeting
"""
ACCEPT_TEXT = "grep -q hello greeting.txt\n"

# Plays `claude`: does in the sandbox what /go and /close do, by FAKE_MODE.
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, pathlib, signal, subprocess, sys, time

mode = os.environ.get("FAKE_MODE", "")
if mode == "stubborn":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({"loggedIn": mode != "logged-out"}))
    sys.exit(0)

state = pathlib.Path(os.environ["FAKE_STATE"])
(state / "started").write_text(json.dumps(sys.argv[1:]))
slug = sys.argv[2].split()[1]
branch = f"feature/{slug}"
card = f".context/tasks/{slug}.md"
conf = pathlib.Path(".claude/workflow.conf").read_text()
target = "dev" if "BRANCH_MODEL=dev" in conf else "main"


def emit(**event):
    print(json.dumps(event), flush=True)


def git(*args):
    subprocess.run(["git", *args], check=True, stdout=subprocess.DEVNULL)


def result(text, error=False):
    emit(type="result", subtype="success", is_error=error, result=text,
         total_cost_usd=1.5, permission_denials=[])


def limit(status):
    emit(type="rate_limit_event", rate_limit_info={"status": status})


def work():
    pathlib.Path("greeting.txt").write_text("bye\n" if mode == "wrong" else "hello\n")
    git("add", "greeting.txt")
    git("commit", "-q", "-m", "feat: greeting")


def close():
    git("rm", "-q", card)
    git("commit", "-q", "-m", f"chore: close task {slug}", "-m", f"Closes-Task: {slug}")
    if "MERGE_MODE=pr" in conf:
        git("push", "-q", "-u", "--force-with-lease", "origin", branch)
    else:
        git("checkout", "-q", target)
        git("merge", "-q", "--ff-only", branch)
        git("branch", "-q", "-d", branch)


def child():
    """A command of the agent: a session of its own, like the /close watcher."""
    process = subprocess.Popen(["sleep", "300"], start_new_session=True)
    (state / "child").write_text(str(process.pid))


(state / "agent").write_text(str(os.getpid()))
emit(type="system", subtype="init",
     apiKeySource="user" if mode == "api-key" else "none")
run_dir = pathlib.Path.cwd().parent
(state / "visible_checks").write_text("\n".join(
    str(path) for path in run_dir.rglob("*") if "accept" in path.name
    or path.name.startswith("check-")))
(state / "card").write_text(pathlib.Path(card).read_text())
limit("allowed")
if mode == "strange-log":
    print("[1, 2]", "not json", sep="\n", flush=True)
    emit(type="result", is_error=False, result={"unexpected": 1})
elif mode == "odd-report":
    work()
    close()
    result("\u0433\u043e\u0442\u043e\u0432\u043e \ud83d")
elif mode == "hang":
    child()
    time.sleep(300)
elif mode in ("limit", "warning"):
    limit("rejected" if mode == "limit" else "allowed_warning")
    result("stopped", error=True)
    sys.exit(1)
elif mode == "gives-up":
    result("hard stop")
elif mode == "keeps-card":
    work()
    git("push", "-q", "-u", "origin", branch)
    result("forgot to close")
elif mode == "early-result":
    work()
    result("waiting for the reviewer")
    time.sleep(1.5)
    close()
    time.sleep(1.5)
    result("done")
    time.sleep(300)
elif mode == "owner-edits":
    work()
    close()
    owner = pathlib.Path(os.environ["FAKE_OWNER"])
    (owner / card).write_text("edited by the owner\n")
    result("done")
elif mode == "owner-branches":
    work()
    close()
    subprocess.run(["git", "branch", branch, "HEAD"], check=True,
                   cwd=os.environ["FAKE_OWNER"])
    result("done")
else:
    work()
    close()
    child()
    result("done")
    time.sleep(300)
'''

FAKE_GH = r'''#!/usr/bin/env python3
import os, pathlib, sys
pathlib.Path(os.environ["FAKE_STATE"], "gh").write_text("\n".join(sys.argv[1:]))
if os.environ.get("FAKE_GH") == "fails":
    sys.exit("gh: not logged in")
print("https://github.com/owner/repo/pull/7")
'''


def is_running(pid):
    """False also for a zombie: nobody may have collected it yet."""
    out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return bool(out.stdout.strip()) and not out.stdout.strip().startswith("Z")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wt-runner-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.state = self.tmp / "state"
        self.state.mkdir()
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        for name, text in (("claude", FAKE_CLAUDE), ("gh", FAKE_GH)):
            (bin_dir / name).write_text(text)
            (bin_dir / name).chmod(0o755)
        self.bin = bin_dir
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("ANTHROPIC_", "CLAUDE", "GIT_"))
        }
        self.env.update(
            PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            XDG_CACHE_HOME=str(self.tmp / "cache"),
            FAKE_STATE=str(self.state),
            PYTHONDONTWRITEBYTECODE="1",
        )

    # --- Helpers ---

    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", *args], cwd=cwd or self.repo, env=self.env, check=True,
            capture_output=True, text=True,
        ).stdout.strip()

    def make_repo(self, branches="trunk", merge="pr", check="true", card="commit",
                  accept=True, timeout="1", hosting="github", extra=""):
        self.target = "dev" if branches == "dev" else "main"
        self.repo = self.tmp / "my repo"
        self.env["FAKE_OWNER"] = str(self.repo)
        self.remote = self.tmp / "remote.git"
        self.git("init", "-q", "--bare", str(self.remote), cwd=self.tmp)
        self.git("init", "-q", "-b", "main", str(self.repo), cwd=self.tmp)
        self.git("config", "user.name", "Owner")
        self.git("config", "user.email", "owner@example.com")
        scripts = self.repo / ".claude/scripts"
        scripts.mkdir(parents=True)
        for name in ("runner.py", "workflow.sh"):
            shutil.copy(ROOT / ".claude/scripts" / name, scripts)
        (self.repo / ".claude/workflow.conf").write_text(
            f"PROFILE=project\nBRANCH_MODEL={branches}\nMERGE_MODE={merge}\n"
            f"HOSTING={hosting}\nCODE_DIR=.\nTASKS_DIR=.context/tasks\n"
            f"RUNNER_CHECK='{check}'\nRUNNER_TIMEOUT={timeout}\n{extra}"
        )
        (self.repo / ".gitignore").write_text(".context/tasks/*.accept.sh\n")
        (self.repo / ".context/tasks").mkdir(parents=True)
        (self.repo / "README.md").write_text("demo\n")
        if card == "commit":
            (self.repo / CARD).write_text(CARD_TEXT)
        self.git("add", ".")
        self.git("commit", "-q", "-m", "init")
        self.git("remote", "add", "origin", str(self.remote))
        if branches == "dev":
            self.git("switch", "-q", "-c", "dev")
            self.git("commit", "-q", "--allow-empty", "-m", "only on dev")
        self.git("push", "-q", "origin", "--all")
        if card == "untracked":
            (self.repo / CARD).write_text(CARD_TEXT)
        if accept:
            (self.repo / ACCEPT).write_text(ACCEPT_TEXT)
        # Unrelated work of the owner: the runner must not touch it.
        (self.repo / "README.md").write_text("demo, edited\n")
        (self.repo / "draft.txt").write_text("draft\n")

    def owner_state(self):
        refs = self.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
        return (
            self.git("branch", "--show-current"),
            [line for line in refs.splitlines() if BRANCH not in line],
            (self.repo / "README.md").read_text(),
            (self.repo / "draft.txt").read_text(),
        )

    def start(self, mode="", **env):
        return subprocess.Popen(
            [sys.executable, ".claude/scripts/runner.py", SLUG],
            cwd=self.repo, env={**self.env, "FAKE_MODE": mode, **env},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def finish(self, process):
        out, err = process.communicate(timeout=90)
        self.err = err
        self.assertTrue(out, err)
        result = json.loads(out)
        self.assertEqual(process.returncode, 0 if result["status"] == "finished" else 1, err)
        saved = list((self.tmp / "cache/workflow-runner").glob("*/*/result.json"))
        self.assertIn(result, [json.loads(path.read_text()) for path in saved])
        return result

    def run_runner(self, mode="", expect="finished", reason=None, **env):
        before = self.owner_state()
        result = self.finish(self.start(mode, **env))
        self.assertEqual(result["status"], expect, f"{result}\n{self.err}")
        if reason:
            self.assertIn(reason, result["reason"])
        self.assertEqual(self.owner_state(), before)
        return result

    def assert_refused(self, reason, mode="", **env):
        result = self.run_runner(mode, expect="error", reason=reason, **env)
        self.assertFalse((self.state / "started").exists(), "the agent was started")
        return result

    def wait_for_child(self):
        for _ in range(200):
            if (self.state / "child").exists():
                return
            time.sleep(0.1)
        self.fail("the fake agent did not start its command")

    def assert_child_stopped(self):
        pid = int((self.state / "child").read_text())
        self.assertFalse(is_running(pid), "a command of the agent is still running")

    def run_dir(self, result):
        return Path(result["log"]).parent

    # --- Success ---

    def test_all_branch_and_merge_modes(self):
        for branches in ("trunk", "dev"):
            for merge in ("pr", "local"):
                with self.subTest(branches=branches, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge)
                    result = self.run_runner()
                    self.assertEqual(result["branch"], BRANCH)
                    self.assertEqual(self.git("show", f"{BRANCH}:greeting.txt"), "hello")
                    self.assertEqual(
                        self.git("merge-base", BRANCH, self.target),
                        self.git("rev-parse", self.target),
                    )
                    self.assertEqual(len(result["commits"]), 2)
                    self.assertEqual(
                        result["checks"],
                        [
                            {"name": "task", "before": 2, "after": 0},
                            {"name": "project", "before": 0, "after": 0},
                        ],
                    )
                    self.assert_child_stopped()
                    self.check_clean_up(result)
                    self.check_next(result, merge)

    def check_clean_up(self, result):
        folder = self.run_dir(result)
        self.assertIsNone(result["sandbox"])
        self.assertFalse((folder / "work").exists() or (folder / "origin.git").exists())
        self.assertEqual((folder / "accept.sh").read_text(), ACCEPT_TEXT)
        self.assertFalse((self.repo / ACCEPT).exists())

    def check_next(self, result, merge):
        """The command in "next" finishes the task after the merge."""
        if merge == "pr":
            self.assertEqual(result["pull_request"], "https://github.com/owner/repo/pull/7")
            gh = (self.state / "gh").read_text()
            self.assertIn(f"--base\n{self.target}\n--head\n{BRANCH}", gh)
            self.assertNotIn(str(self.tmp), gh)
            self.git("push", "-q", "origin", f"{BRANCH}:{self.target}")
            state = ["bash", ".claude/scripts/workflow.sh", "merge-state", BRANCH, self.target]
            out = subprocess.run(state, cwd=self.repo, env=self.env, capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), "MERGED")
        else:
            self.assertIsNone(result["pull_request"])
            self.assertEqual(self.git("ls-remote", "origin", BRANCH), "")
        subprocess.run(
            ["bash", "-c", result["next"]], cwd=self.repo, env=self.env, check=True,
            capture_output=True,
        )
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertEqual(self.git("show", f"{self.target}:greeting.txt"), "hello")

    def test_agent_knows_the_runner(self):
        """/go learns that the runner delivers the branch, so its report does not
        speak about the pull request."""
        self.make_repo()
        self.run_runner()
        command = json.loads((self.state / "started").read_text())
        self.assertEqual(command[:2], ["-p", f"/go {SLUG} --runner"])

    def test_branch_with_plan(self):
        self.make_repo()
        self.git("stash", "-q")
        self.git("switch", "-q", "-c", BRANCH)
        (self.repo / CARD).write_text(CARD_TEXT + "\n## Plan\n")
        self.git("commit", "-q", "-am", "docs: plan")
        plan = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("stash", "pop", "-q")
        self.run_runner()
        self.assertIn("## Plan", (self.state / "card").read_text())
        self.git("merge-base", "--is-ancestor", plan, BRANCH)

    def test_untracked_card(self):
        self.make_repo(card="untracked")
        result = self.run_runner()
        self.assertIn(f"docs: card {SLUG}", result["commits"][0])
        self.assertFalse((self.repo / CARD).exists())

    def test_edited_card(self):
        self.make_repo()
        (self.repo / CARD).write_text(CARD_TEXT + "new detail\n")
        result = self.run_runner()
        self.assertIn("new detail", (self.state / "card").read_text())
        self.assertIn("docs: card", result["commits"][0])
        self.assertEqual(self.git("status", "--porcelain", CARD), "")
        self.check_next(result, "pr")

    def test_early_result(self):
        self.make_repo()
        self.assertEqual(self.run_runner("early-result")["report"], "done")

    def test_base_is_origin(self):
        self.make_repo()
        self.git("commit", "-q", "--allow-empty", "-m", "on origin only")
        ahead = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "main")
        self.git("reset", "-q", "--soft", "HEAD~1")
        self.assertEqual(len(self.run_runner()["commits"]), 2)
        self.git("merge-base", "--is-ancestor", ahead, BRANCH)

    def test_report_does_not_fit_the_encoding(self):
        self.make_repo()
        result = self.run_runner("odd-report", PYTHONIOENCODING="latin-1")
        self.assertEqual(result["report"], "\u0433\u043e\u0442\u043e\u0432\u043e ?")

    def test_slow_pre_push_hook(self):
        self.make_repo()
        runner = self.repo / ".claude/scripts/runner.py"
        text = runner.read_text()
        self.assertIn("NETWORK_TIMEOUT = 120", text)
        runner.write_text(text.replace("NETWORK_TIMEOUT = 120", "NETWORK_TIMEOUT = 5"))
        hook = self.repo / ".git/hooks/pre-push"
        hook.write_text("#!/bin/sh\nsleep 7\n")
        hook.chmod(0o755)
        self.assertTrue(self.run_runner()["pull_request"])

    def test_acceptance_is_hidden_from_the_agent(self):
        self.make_repo()
        self.run_runner()
        self.assertEqual((self.state / "visible_checks").read_text(), "")

    def test_only_one_check_is_enough(self):
        for options in ({"accept": False}, {"check": ""}):
            with self.subTest(options):
                self.setUp()
                self.make_repo(**options)
                self.assertEqual(len(self.run_runner()["checks"]), 1)

    # --- The agent does not finish ---

    def test_failed_acceptance(self):
        self.make_repo()
        result = self.run_runner("wrong", "check-failed", "task")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertTrue(Path(result["sandbox"], "work").is_dir())
        self.assertTrue((self.repo / ACCEPT).exists())
        self.assertFalse((self.state / "gh").exists())

    def test_agent_gives_up(self):
        self.make_repo()
        result = self.run_runner("gives-up", "stopped", "not closed")
        self.assertEqual(result["report"], "hard stop")

    def test_card_is_not_deleted(self):
        self.make_repo()
        self.run_runner("keeps-card", "stopped", "card is not deleted")

    def test_timeout(self):
        self.make_repo(timeout="0.05")
        self.run_runner("hang", "timeout")
        self.assert_child_stopped()

    def test_limit(self):
        self.make_repo()
        self.run_runner("limit", "limit")

    def test_limit_warning_is_not_a_limit(self):
        self.make_repo()
        self.run_runner("warning", "stopped")

    def test_api_key_source(self):
        self.make_repo()
        self.run_runner("api-key", "error", "API key")

    def test_strange_log(self):
        self.make_repo()
        self.run_runner("strange-log", "stopped")

    def test_unexpected_error_still_gives_json(self):
        self.make_repo()
        (self.bin / "claude").write_text("#!/bin/sh\necho '[]'\n")
        self.assert_refused("AttributeError")

    def test_interrupted(self):
        self.make_repo()
        process = self.start("hang")
        self.wait_for_child()
        time.sleep(1)
        process.send_signal(signal.SIGTERM)
        result = self.finish(process)
        self.assertEqual(result["status"], "stopped")
        self.assertIn("SIGTERM", result["reason"])
        self.assert_child_stopped()

    def test_closed_terminal(self):
        self.make_repo()
        process = self.start("hang")
        self.wait_for_child()
        time.sleep(1)
        process.send_signal(signal.SIGHUP)
        result = self.finish(process)
        self.assertEqual(result["status"], "stopped")
        self.assertIn("SIGHUP", result["reason"])
        self.assert_child_stopped()

    def test_interrupted_while_the_agent_stops(self):
        self.make_repo()
        process = self.start("stubborn")
        self.wait_for_child()
        # The task is finished, and the runner waits for the agent to exit.
        time.sleep(3)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(self.finish(process)["status"], "stopped")
        self.assertFalse(is_running((self.state / "agent").read_text()))
        self.assert_child_stopped()

    # --- Refusals before the run ---

    def test_foreign_auth(self):
        self.make_repo()
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                     "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"):
            with self.subTest(name):
                self.assert_refused(name, **{name: "1"})

    def test_logged_out(self):
        self.make_repo()
        self.assert_refused("not logged in", "logged-out")

    def test_no_ps(self):
        self.make_repo()
        for tool in ("git", "bash", "cat", "dirname", "basename"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.assert_refused("ps is not installed", PATH=str(self.bin))

    def test_profile(self):
        self.make_repo(extra="PROFILE=own-oss\n")
        self.assert_refused("PROFILE=project")

    def test_workflow_not_in_git(self):
        self.make_repo()
        self.git("rm", "-q", "-r", "--cached", ".claude")
        self.git("commit", "-q", "-m", "hide the workflow")
        self.git("push", "-q", "origin", "main")
        self.assert_refused("not in git")

    def test_ignored_card(self):
        self.make_repo(card="none")
        (self.repo / ".git/info/exclude").write_text(".context/\n")
        (self.repo / CARD).write_text(CARD_TEXT)
        self.assert_refused("ignored by git")

    def test_no_integration_branch(self):
        self.make_repo(merge="local")
        conf = self.repo / ".claude/workflow.conf"
        conf.write_text(conf.read_text().replace("=trunk", "=dev"))
        self.assert_refused("dev does not exist")

    def test_card_refusals(self):
        self.make_repo(card="none")
        self.assert_refused("no card")
        card = self.repo / CARD
        card.write_text(CARD_TEXT.replace("status: next", "status: rejected"))
        self.assert_refused("rejected")
        card.write_text(CARD_TEXT.replace("status: next", "status: next\ndepends: closed, other"))
        (self.repo / ".context/tasks/other.md").write_text(CARD_TEXT)
        self.assertNotIn("closed", self.assert_refused("open tasks: other")["reason"])

    def test_unpushed_card(self):
        self.make_repo()
        (self.repo / CARD).write_text(CARD_TEXT + "new detail\n")
        self.git("commit", "-q", "-m", "docs: card", CARD)
        self.assert_refused("not on origin")

    def test_staged_or_unpushed_dependency(self):
        self.make_repo(card="none")
        (self.repo / CARD).write_text(CARD_TEXT.replace("priority: 1", "depends: other"))
        other = ".context/tasks/other.md"
        (self.repo / other).write_text(CARD_TEXT)
        self.git("add", other)
        self.assert_refused("open tasks: other")
        self.git("commit", "-q", "-m", "docs: card other", other)
        self.assert_refused("open tasks: other")

    def test_branch_named_feature(self):
        self.make_repo()
        self.git("branch", "feature")
        self.assert_refused("the branch feature")

    def test_existing_branch(self):
        self.make_repo()
        self.git("branch", BRANCH)
        self.git("push", "-q", "origin", BRANCH)
        self.assert_refused("already on origin")
        self.git("push", "-q", "origin", f":{BRANCH}")
        self.git("switch", "-q", BRANCH)
        self.assert_refused("checked out")
        self.git("commit", "-q", "-am", "code")
        self.git("switch", "-q", "main")
        self.assert_refused("more than the card")

    def test_nothing_to_accept_with(self):
        self.make_repo(check="", accept=False)
        self.assert_refused("nothing to accept with")

    def test_useless_checks(self):
        self.make_repo(check="false")
        self.assert_refused("RUNNER_CHECK does not pass")
        self.setUp()
        self.make_repo()
        (self.repo / ACCEPT).write_text("true\n")
        self.assert_refused("proves nothing")

    def test_check_timeout(self):
        self.make_repo(check="sleep 300", timeout="0.02")
        result = self.assert_refused("RUNNER_CHECK does not pass")
        self.assertEqual(result["checks"][1]["before"], "timeout")
        self.assertIsNone(result["sandbox"])

    def test_second_runner(self):
        self.make_repo()
        first = self.start("hang")
        self.wait_for_child()
        second = self.finish(self.start())
        self.assertIn("another runner", second["reason"])
        first.send_signal(signal.SIGTERM)
        self.finish(first)

    # --- Delivery ---

    def test_push_fails(self):
        self.make_repo()
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.run_runner(expect="error", reason="not pushed")
        self.assertEqual(result["branch"], BRANCH)
        self.assertEqual(self.git("show", f"{BRANCH}:greeting.txt"), "hello")

    def test_gh_fails(self):
        self.make_repo()
        result = self.run_runner(FAKE_GH="fails")
        self.assertIsNone(result["pull_request"])
        self.assertIn("by hand", result["notes"][-1])

    def test_no_gh(self):
        self.make_repo()
        (self.bin / "gh").unlink()
        # Only the tools the runner needs: a real gh must not be found.
        for tool in ("git", "bash", "ps", "cat", "grep", "sed", "sleep", "dirname",
                     "basename", "true"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        (self.bin / "python3").symlink_to(sys.executable)
        self.env["PATH"] = str(self.bin)
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho https://github.com/owner/repo/pull/new/x >&2\n")
        hook.chmod(0o755)
        result = self.run_runner()
        self.assertIsNone(result["pull_request"])
        self.assertIn("by hand: https://github.com/owner/repo/pull/new/x", result["notes"][-1])
        self.assertTrue(self.git("ls-remote", "origin", BRANCH))

    def test_gitlab_push_options(self):
        self.make_repo(hosting="gitlab")
        self.git("config", "receive.advertisePushOptions", "true", cwd=self.remote)
        hook = self.remote / "hooks/pre-receive"
        hook.write_text(
            '#!/bin/sh\nenv | grep ^GIT_PUSH_OPTION_ > "$FAKE_STATE/options"\n'
            "echo https://gitlab.com/owner/repo/-/merge_requests/3 >&2\n"
        )
        hook.chmod(0o755)
        result = self.run_runner()
        self.assertEqual(
            result["pull_request"], "https://gitlab.com/owner/repo/-/merge_requests/3"
        )
        options = (self.state / "options").read_text()
        self.assertIn("merge_request.target=main", options)
        self.assertIn("merge_request.title=Add a greeting", options)

    def test_clean_up_fails(self):
        self.make_repo()
        (self.repo / CARD).write_text(CARD_TEXT + "new detail\n")
        (self.repo / ".git/index.lock").write_text("")
        result = self.run_runner()
        self.assertTrue(result["pull_request"])
        self.assertIn("clean-up failed", result["notes"][0])

    def test_owner_edits_the_card_during_the_run(self):
        self.make_repo(card="untracked")
        result = self.run_runner("owner-edits")
        self.assertEqual((self.repo / CARD).read_text(), "edited by the owner\n")
        self.assertIn("changed during the run", result["notes"][0])

    def test_owner_creates_the_branch_during_the_run(self):
        self.make_repo()
        result = self.run_runner("owner-branches", "error", "changed during the run")
        self.assertEqual(self.git("rev-parse", BRANCH), self.git("rev-parse", "main"))
        self.assertTrue(Path(result["sandbox"], "work").is_dir())


def run_parallel():
    """The tests wait for processes most of the time, so run them side by side."""
    names = unittest.defaultTestLoader.getTestCaseNames(RunnerTest)

    def run_one(name):
        result = unittest.TestResult()
        RunnerTest(name).run(result)
        return name, result.failures + result.errors

    failed = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name, problems in pool.map(run_one, names):
            failed += bool(problems)
            for _, text in problems:
                print(f"FAIL: {name}\n{text}", file=sys.stderr)
    print(f"{'FAILED' if failed else 'OK'}: {len(names)} tests, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run_parallel())
