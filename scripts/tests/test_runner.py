#!/usr/bin/env python3
"""Checks .claude/scripts/runner.py with a fake claude, a fake gh and a fake docker.

No network, no subscription usage. Usage: python3 scripts/tests/test_runner.py
With WT_DOCKER_TESTS=1 one more test runs real containers: it needs Docker and, for
the first build of its image, the network.
"""
import ipaddress
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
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
(state / "env").write_text(json.dumps(dict(os.environ)))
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
    text = "bye\n" if mode == "wrong" else "hello\n"
    if mode == "commits-token":
        text += os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "") + "\n"
    pathlib.Path("greeting.txt").write_text(text)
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
elif mode == "prints-token":
    token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")
    emit(type="user", text=f"CLAUDE_CODE_OAUTH_TOKEN={token}")
    work()
    close()
    result(f"my token is {token}")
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

# Plays `docker`: a container is the command run here with only the variables given
# by -e, the PATH of the "image" (FAKE_IMAGE_PATH) and the FAKE_* settings of the test.
# An image is a file {"id", "created"} under images/, named after its tag.
FAKE_DOCKER = r'''#!/usr/bin/env python3
import hashlib, json, os, pathlib, signal, subprocess, sys, time

state = pathlib.Path(os.environ["FAKE_STATE"])
containers = state / "containers"
images = state / "images"
networks = state / "networks"
for folder in (containers, images, networks):
    folder.mkdir(exist_ok=True)
mode = os.environ.get("FAKE_DOCKER", "")
args = sys.argv[1:]
with open(state / "docker.jsonl", "a") as calls:
    calls.write(json.dumps(args) + "\n")


def image_file(name):
    return images / name.replace("/", "_").replace(":", "_")


def make_image(name):
    made = time.time_ns()
    image_id = "sha256:" + hashlib.sha256(f"{name} {made}".encode()).hexdigest()
    created = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{made % 10**9:09d}Z"
    image_file(name).write_text(json.dumps({"id": image_id, "created": created}))


if args[0] == "version":
    sys.exit("Cannot connect to the Docker daemon" if mode == "down" else 0)
if args[:2] == ["image", "inspect"]:
    assert args[2:4] == ["--format", "{{.Id}} {{.Created}}"], args
    if not image_file(args[4]).exists():
        sys.exit(f"No such image: {args[4]}")
    image = json.loads(image_file(args[4]).read_text())
    print(image["id"], image["created"])
    sys.exit(0)
if args[:2] == ["image", "rm"]:
    # A tag goes; an id stays: the tests see the call in docker.jsonl.
    image_file(args[2]).unlink(missing_ok=True)
    sys.exit(0)
if args[0] == "tag":
    found = [path for path in images.iterdir() if args[1] in path.read_text()]
    if not found:
        sys.exit(f"No such image: {args[1]}")
    image_file(args[2]).write_text(found[0].read_text())
    sys.exit(0)
if args[0] == "build":
    assert args[-1] == "-", args
    builds = len(list(state.glob("build-*.tar")))
    (state / f"build-{builds}.tar").write_bytes(sys.stdin.buffer.read())
    if mode == "build-fails":
        sys.exit("E: Unable to fetch")
    make_image(args[args.index("-t") + 1])
    sys.exit(0)
if args[0] == "pull":
    make_image(args[1])
    sys.exit(0)
if args[:2] == ["network", "inspect"]:
    sys.exit(0 if (networks / args[2]).exists() else 1)
if args[:2] == ["network", "create"]:
    if mode == "network-race":
        (networks / args[-1]).write_text("")
    if mode in ("network-race", "no-network"):
        sys.exit(f"network with name {args[-1]} already exists")
    (networks / args[-1]).write_text("")
    sys.exit(0)
if args[:2] == ["rm", "-f"]:
    record = containers / args[2]
    if not record.exists():
        sys.exit(f"No such container: {args[2]}")
    try:
        os.killpg(int(record.read_text()), signal.SIGKILL)
    except ProcessLookupError:
        pass
    record.unlink()
    sys.exit(0)
assert args[0] == "run", args

env, workdir, name, index = {}, "/", None, 1
while args[index].startswith("-"):
    flag = args[index]
    if flag in ("--rm", "--init"):
        index += 1
        continue
    value = args[index + 1]
    index += 2
    if flag == "--name":
        name = value
    elif flag == "-w":
        workdir = value
    elif flag == "-e":
        key, separator, text = value.partition("=")
        if separator:
            env[key] = text
        elif key in os.environ:
            env[key] = os.environ[key]
command = args[index + 1:]
if mode == "broken-" + command[0]:
    sys.exit(125)
if mode == "no-claude" and command[0] == "claude":
    sys.exit(127)
env.update({key: value for key, value in os.environ.items() if key.startswith("FAKE_")})
env.update(PATH=os.environ["FAKE_IMAGE_PATH"], FAKE_IN_CONTAINER=name)
process = subprocess.Popen(command, cwd=workdir, env=env, start_new_session=True)
(containers / name).write_text(str(process.pid))
signal.signal(signal.SIGTERM, lambda *_: process.send_signal(signal.SIGTERM))
code = process.wait()
(containers / name).unlink(missing_ok=True)
sys.exit(code)
'''

# On the host in the docker isolation: the runner must not start it.
HOST_CLAUDE = """#!/bin/sh
touch "$FAKE_STATE/host-claude"
exit 1
"""
TOKEN_VALUE = "sk-ant-oat01-fake-token"
DOCKER_CONF = "RUNNER_ISOLATION=docker\n"

# Plays `claude` in a real container: looks around, writes what it found to
# probe.json in the task branch, and closes the task like /go.
PROBE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, pathlib, socket, subprocess, sys, time

if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({"loggedIn": bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"))}))
    sys.exit(0)
slug = sys.argv[2].split()[1]
card = pathlib.Path(f".context/tasks/{slug}.md")
text = card.read_text()
if "mode: hang" in text:
    time.sleep(300)
owner_home = text.split("owner-home: ")[1].split()[0]
run_dir = str(pathlib.Path.cwd().parent)
seen = []
for folder, names, files in os.walk(owner_home):
    for name in names + files:
        path = os.path.join(folder, name)
        # The way down to the run directory is there, nothing else.
        if not run_dir.startswith(path + "/"):
            seen.append(path)
    names[:] = [name for name in names if run_dir.startswith(os.path.join(folder, name) + "/")]
paths = [line.split(": ")[1] for line in text.splitlines() if line.startswith("absent: ")]
probe = {
    "address": socket.gethostbyname(socket.gethostname()),
    "owner_files": seen,
    "run_dir": sorted(os.listdir(run_dir)),
    "present": [path for path in paths if os.path.lexists(path)],
    "env": sorted(os.environ),
}
pathlib.Path("probe.json").write_text(json.dumps(probe, indent=1))
pathlib.Path("greeting.txt").write_text("hello\n")
for command in (
    ["add", "probe.json", "greeting.txt"],
    ["commit", "-q", "-m", "feat: greeting"],
    ["rm", "-q", str(card)],
    ["commit", "-q", "-m", f"chore: close task {slug}", "-m", f"Closes-Task: {slug}"],
    ["push", "-q", "-u", "origin", f"feature/{slug}"],
):
    subprocess.run(["git", *command], check=True)
print(json.dumps({"type": "system", "subtype": "init", "apiKeySource": "none"}))
print(json.dumps({"type": "result", "is_error": False, "result": "done"}), flush=True)
'''

PROBE_IMAGE = """\
FROM debian:13-slim
RUN apt-get update \\
 && apt-get install -y --no-install-recommends bash git procps python3 \\
 && rm -rf /var/lib/apt/lists/*
COPY claude /usr/local/bin/claude
"""
# The task check of the real container: the token and Docker stay outside.
PROBE_ACCEPT = """set -e
grep -q hello greeting.txt
test -z "${CLAUDE_CODE_OAUTH_TOKEN-}"
test ! -e /var/run/docker.sock
"""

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
        self.cache = self.tmp / "cache"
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
            XDG_CACHE_HOME=str(self.cache),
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
        shutil.copytree(ROOT / ".claude/runner", self.repo / ".claude/runner")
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
        saved = list((self.cache / "workflow-runner").glob("*/*/result.json"))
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

    def use_docker(self, token=True):
        """The docker isolation: claude only in the image, the owner's secrets outside."""
        image_bin = self.tmp / "image-bin"
        image_bin.mkdir()
        (self.bin / "claude").rename(image_bin / "claude")
        (self.bin / "claude").write_text(HOST_CLAUDE)
        (self.bin / "docker").write_text(FAKE_DOCKER)
        for name in ("claude", "docker"):
            (self.bin / name).chmod(0o755)
        self.env.update(
            FAKE_IMAGE_PATH=f"{image_bin}{os.pathsep}{os.environ['PATH']}",
            XDG_CONFIG_HOME=str(self.tmp / "config"),
            GH_TOKEN="gh-secret",
            SSH_AUTH_SOCK=str(self.tmp / "agent.sock"),
        )
        if token:
            self.env["CLAUDE_CODE_OAUTH_TOKEN"] = TOKEN_VALUE

    def forget_the_task(self):
        """Undo a delivered task, so the runner can do it again."""
        self.git("push", "-q", "origin", "--delete", BRANCH)
        self.git("branch", "-q", "-D", BRANCH)
        (self.repo / ACCEPT).write_text(ACCEPT_TEXT)

    def image_path(self, name):
        """The file of an image in the fake docker: image_file() there."""
        return self.state / "images" / name.replace("/", "_").replace(":", "_")

    def add_image(self, name, created, image_id="sha256:old"):
        self.image_path(name).parent.mkdir(exist_ok=True)
        record = {"id": image_id, "created": created}
        self.image_path(name).write_text(json.dumps(record))

    def image(self, name):
        return json.loads(self.image_path(name).read_text())

    def default_tag(self, ref="HEAD"):
        return "workflow-runner:" + self.git("rev-parse", f"{ref}:.claude/runner")[:12]

    def built_dockerfile(self, number=0):
        with tarfile.open(self.state / f"build-{number}.tar") as context:
            return context.extractfile("Dockerfile").read().decode()

    def assert_run_tag(self, image_id):
        """Containers start by a tag of the run on the image, removed at the end."""
        tags = [args for args in self.docker_calls() if args[0] == "tag"]
        self.assertEqual(len(tags), 1, tags)
        _, source, tag = tags[0]
        self.assertEqual(source, image_id)
        self.assertTrue(tag.startswith(f"workflow-runner-run:{SLUG}-"), tag)
        for args in self.containers().values():
            self.assertIn(tag, args)
        self.assertEqual(self.docker_calls()[-1], ["image", "rm", tag])
        self.assertFalse(self.image_path(tag).exists())

    def docker_builds(self):
        return [args for args in self.docker_calls() if args[0] == "build"]

    def docker_calls(self):
        path = self.state / "docker.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def containers(self):
        """{name: command} of every `docker run`."""
        found = {}
        for args in self.docker_calls():
            if args[0] == "run":
                found[args[args.index("--name") + 1]] = args
        return found

    def assert_no_containers(self):
        left = list((self.state / "containers").glob("*"))
        self.assertEqual(left, [], "a container is left")
        removed = {args[2] for args in self.docker_calls() if args[:2] == ["rm", "-f"]}
        self.assertEqual(set(self.containers()), removed)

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

    # --- Docker ---

    def test_docker(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner()
        self.assertFalse((self.state / "host-claude").exists(), "claude ran on the host")
        env = json.loads((self.state / "env").read_text())
        self.assertTrue(env["FAKE_IN_CONTAINER"])
        self.assertEqual(env["HOME"], "/home/runner")
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], TOKEN_VALUE)
        for name in ("GH_TOKEN", "SSH_AUTH_SOCK", "XDG_CACHE_HOME"):
            self.assertNotIn(name, env)

        containers = self.containers()
        commands = [args[args.index("--init") :] for args in containers.values()]
        # auth status, the checks before, the agent, the checks after.
        self.assertEqual(len(containers), 6, commands)
        allowed = (str(self.run_dir(result)), tempfile.gettempdir())
        for args in containers.values():
            self.assertIn(f"{os.getuid()}:{os.getgid()}", args)
            self.assertNotIn(TOKEN_VALUE, json.dumps(args))
            mounts = [args[i + 1].split(":")[0] for i, a in enumerate(args) if a == "-v"]
            for mount in mounts:
                self.assertTrue(mount.startswith(allowed), mount)
            with_token = "CLAUDE_CODE_OAUTH_TOKEN" in args
            self.assertEqual(with_token, "claude" in args, args)
        self.assert_no_containers()
        self.check_next(result, "pr")

    def test_docker_image(self):
        """A missing default image is built, a missing named one pulled, a ready one used."""
        for image, ready, expected in (
            ("", False, [["build", "-t"]]),
            ("registry.example/team/image:1", False, [["pull", "registry.example/team/image:1"]]),
            ("ready:1", True, []),
        ):
            with self.subTest(image=image, ready=ready):
                self.setUp()
                self.make_repo(extra=f"{DOCKER_CONF}RUNNER_IMAGE={image}\n")
                self.use_docker()
                if ready:
                    self.add_image(image, "2099-01-01T00:00:00.000000000Z", "sha256:ready")
                self.run_runner()
                made = [args for args in self.docker_calls() if args[0] in ("build", "pull")]
                self.assertEqual([args[: len(e)] for args, e in zip(made, expected)], expected)
                self.assertEqual(len(made), len(expected))
                self.assert_run_tag(self.image(image or self.default_tag())["id"])

    def test_docker_image_from_the_base_commit(self):
        """The context is .claude/runner of the base commit, its tree is the tag."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        dockerfile = self.repo / ".claude/runner/Dockerfile"
        committed = dockerfile.read_text()
        dockerfile.write_text(committed + "RUN echo uncommitted\n")
        first = self.default_tag()
        self.run_runner()
        self.assertEqual(self.built_dockerfile(0), committed)
        self.assertTrue(self.image_path(first).exists())

        # A committed edit of any file of the context gives a new tag and a build.
        self.forget_the_task()
        (self.repo / ".claude/runner/extra.txt").write_text("for COPY\n")
        self.git("add", ".claude/runner/extra.txt")
        self.git("commit", "-q", "-m", "extra file", "--", ".claude/runner/extra.txt")
        self.git("push", "-q", "origin", "main")
        second = self.default_tag()
        self.assertNotEqual(first, second)
        self.run_runner()
        builds = self.docker_builds()
        self.assertEqual([args[2] for args in builds], [first, second])
        with tarfile.open(self.state / "build-1.tar") as context:
            self.assertIn("extra.txt", context.getnames())

    def test_docker_image_without_dockerfile(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.git("rm", "-q", "-r", ".claude/runner")
        self.git("commit", "-q", "-m", "no runner image")
        self.git("push", "-q", "origin", "main")
        (self.repo / "README.md").write_text("demo, edited\n")
        self.assert_refused(".claude/runner/Dockerfile is not in main")

    def test_docker_image_is_rebuilt_when_old(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        tag = self.default_tag()
        self.add_image(tag, "2020-01-01T10:00:00.123456789Z")
        result = self.run_runner()
        builds = self.docker_builds()
        self.assertEqual(builds, [["build", "-t", tag, "--pull", "--no-cache", "-"]])
        self.assertIn(["image", "rm", "sha256:old"], self.docker_calls())
        new_id = self.image(tag)["id"]
        self.assertNotEqual(new_id, "sha256:old")
        self.assert_run_tag(new_id)
        self.assertEqual(result["notes"], [])

    def test_docker_image_fresh_is_not_rebuilt(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        made = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 86400))
        self.add_image(self.default_tag(), made + ".5+00:00")
        self.run_runner()
        self.assertEqual(self.docker_builds(), [])

    def test_docker_image_rebuild_fails(self):
        """Without the network the old image still serves."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        tag = self.default_tag()
        self.add_image(tag, "2020-01-01T10:00:00.123456789Z")
        result = self.run_runner(FAKE_DOCKER="build-fails")
        self.assertIn(f"the rebuild of {tag} failed", " ".join(result["notes"]))
        self.assertNotIn(["image", "rm", "sha256:old"], self.docker_calls())
        self.assert_run_tag("sha256:old")

    def test_docker_image_build_fails(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        reason = f"docker build of {self.default_tag()} failed"
        self.assert_refused(reason, FAKE_DOCKER="build-fails")

    def test_docker_network(self):
        """Every container is in the network of the runner, created once."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.run_runner()
        self.forget_the_task()
        self.run_runner()
        creates = [args for args in self.docker_calls() if args[:2] == ["network", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0][-1], "workflow-runner")
        for args in self.containers().values():
            self.assertIn("--network workflow-runner", " ".join(args))

    def test_docker_network_race(self):
        """Another run created the network between the inspect and the create."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.run_runner(FAKE_DOCKER="network-race")

    def test_docker_network_refusal(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.assert_refused("docker cannot create the network workflow-runner",
                            FAKE_DOCKER="no-network")
        self.assertEqual(self.containers(), {})

    def test_docker_token_file(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker(token=False)
        token_file = self.tmp / "config/workflow-runner/claude-token"
        token_file.parent.mkdir(parents=True)
        token_file.write_text(TOKEN_VALUE + "\n")
        self.run_runner()
        env = json.loads((self.state / "env").read_text())
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], TOKEN_VALUE)

    def test_docker_refusals(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker(token=False)
        self.assert_refused("claude setup-token")
        self.env["CLAUDE_CODE_OAUTH_TOKEN"] = TOKEN_VALUE
        self.assert_refused("docker is not available", FAKE_DOCKER="down")
        self.assert_refused("has no claude", FAKE_DOCKER="no-claude")
        self.assert_refused("docker cannot run", FAKE_DOCKER="broken-claude")
        self.assertFalse((self.state / "host-claude").exists())
        self.assert_no_containers()

    def test_docker_identity_from_the_environment(self):
        """Git takes the owner's name from variables the container does not get."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.git("config", "--unset", "user.name")
        self.git("config", "--unset", "user.email")
        self.env["GIT_CONFIG_GLOBAL"] = str(self.tmp / "no-gitconfig")
        for role in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{role}_NAME"] = "Owner"
            self.env[f"GIT_{role}_EMAIL"] = "owner@example.com"
        self.run_runner()
        self.assertEqual(self.git("log", "-1", "--format=%ae", BRANCH), "owner@example.com")

    def test_unknown_isolation(self):
        self.make_repo(extra="RUNNER_ISOLATION=podman\n")
        self.assert_refused("RUNNER_ISOLATION=podman is unknown")

    def test_docker_fails_in_a_check(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.assert_refused("docker cannot run the task check", FAKE_DOCKER="broken-bash")
        self.assertIsNone(result["sandbox"])

    def test_docker_token_is_hidden(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner("prints-token")
        self.assertEqual(result["report"], "my token is ***")
        log = Path(result["log"]).read_text()
        self.assertNotIn(TOKEN_VALUE, log)
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN=***", log)
        saved = (self.run_dir(result) / "result.json").read_text()
        self.assertNotIn(TOKEN_VALUE, saved)

    def test_docker_token_in_commits(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.run_runner("commits-token", "error", "contain CLAUDE_CODE_OAUTH_TOKEN")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")

    def test_real_docker(self):
        if os.environ.get("WT_DOCKER_TESTS") != "1":
            self.skipTest("set WT_DOCKER_TESTS=1")
        # The owner's home with the secrets the container must not see. The run
        # directory lies in its .cache, as in a real run.
        home = self.tmp / "home"
        for secret in (".ssh/id_ed25519", ".config/gh/hosts.yml", ".claude/settings.json"):
            (home / secret).parent.mkdir(parents=True)
            (home / secret).write_text("secret\n")
        build = self.tmp / "image"
        build.mkdir()
        (build / "Dockerfile").write_text(PROBE_IMAGE)
        (build / "claude").write_text(PROBE_CLAUDE)
        (build / "claude").chmod(0o755)
        image = "wt-runner-probe:test"
        built = subprocess.run(["docker", "build", "-q", "-t", image, str(build)],
                               capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)
        del self.env["XDG_CACHE_HOME"]
        self.cache = home / ".cache"
        self.env.update(
            HOME=str(home),
            CLAUDE_CODE_OAUTH_TOKEN=TOKEN_VALUE,
            GH_TOKEN="gh-secret",
            SSH_AUTH_SOCK=str(home / "agent.sock"),
        )
        absent = [str(home / ".ssh"), str(home / ".config/gh"), str(home / ".claude"),
                  str(Path.home()), "/var/run/docker.sock", "/run/docker.sock"]
        card = CARD_TEXT + f"\nowner-home: {home}\n" + "".join(f"absent: {p}\n" for p in absent)

        for mode in ("", "hang"):
            with self.subTest(mode=mode):
                for folder in (self.tmp / "my repo", self.tmp / "remote.git"):
                    shutil.rmtree(folder, ignore_errors=True)
                self.make_repo(timeout="0.1" if mode else "1",
                               extra=f"{DOCKER_CONF}RUNNER_IMAGE={image}\n")
                (self.repo / ACCEPT).write_text(PROBE_ACCEPT)
                (self.repo / CARD).write_text(card + (f"mode: {mode}\n" if mode else ""))
                result = self.run_runner(expect="timeout" if mode else "finished")
                run_dir = self.run_dir(result)
                self.assertTrue(str(run_dir).startswith(str(home / ".cache")))
                left = subprocess.run(
                    ["docker", "ps", "-aq", "--filter", f"label=workflow-runner={run_dir.name}"],
                    capture_output=True, text=True, check=True,
                ).stdout
                self.assertEqual(left, "", "a container is left")
                tag = subprocess.run(
                    ["docker", "image", "inspect", f"workflow-runner-run:{run_dir.name}"],
                    capture_output=True,
                )
                self.assertNotEqual(tag.returncode, 0, "the tag of the run is left")
                if not mode:
                    probe = json.loads(self.git("show", f"{BRANCH}:probe.json"))
                    self.assertEqual(probe["owner_files"], [str(run_dir)])
                    self.assertEqual(probe["run_dir"], ["origin.git", "work"])
                    self.assertEqual(probe["present"], [])
                    self.assertNotIn("GH_TOKEN", probe["env"])
                    self.assertNotIn("SSH_AUTH_SOCK", probe["env"])
                    self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", probe["env"])
                    subnets = subprocess.run(
                        ["docker", "network", "inspect", "workflow-runner", "--format",
                         "{{range .IPAM.Config}}{{.Subnet}} {{end}}"],
                        capture_output=True, text=True, check=True,
                    ).stdout.split()
                    address = ipaddress.ip_address(probe["address"])
                    self.assertTrue(
                        any(address in ipaddress.ip_network(net) for net in subnets),
                        (address, subnets),
                    )
                    # Files of the container belong to the owner: the runner removed them.
                    self.assertFalse((run_dir / "work").exists())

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
        for docker in (False, True):
            with self.subTest(docker=docker):
                self.setUp()
                self.make_repo(timeout="0.05", extra=DOCKER_CONF if docker else "")
                if docker:
                    self.use_docker()
                self.run_runner("hang", "timeout")
                self.assert_child_stopped()
                if docker:
                    self.assert_no_containers()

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
        for docker in (False, True):
            with self.subTest(docker=docker):
                self.setUp()
                self.make_repo(extra=DOCKER_CONF if docker else "")
                if docker:
                    self.use_docker()
                process = self.start("stubborn")
                self.wait_for_child()
                # The task is finished, and the runner waits for the agent to exit.
                time.sleep(3)
                process.send_signal(signal.SIGTERM)
                self.assertEqual(self.finish(process)["status"], "stopped")
                self.assertFalse(is_running((self.state / "agent").read_text()))
                self.assert_child_stopped()
                if docker:
                    self.assert_no_containers()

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
        return name, result.failures + result.errors, result.skipped

    failed = skipped = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name, problems, skips in pool.map(run_one, names):
            failed += bool(problems)
            skipped += bool(skips)
            for _, text in problems:
                print(f"FAIL: {name}\n{text}", file=sys.stderr)
    print(
        f"{'FAILED' if failed else 'OK'}: {len(names)} tests, {failed} failed, {skipped} skipped"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run_parallel())
