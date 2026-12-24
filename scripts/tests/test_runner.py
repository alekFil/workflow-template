#!/usr/bin/env python3
"""Checks .claude/scripts/runner.py with a fake claude, a fake gh and a fake docker.

No network, no subscription usage. Usage: python3 scripts/tests/test_runner.py
With WT_DOCKER_TESTS=1 one more test runs real containers: it needs Docker and, for
the first build of its image, the network.
"""
import base64
import hashlib
import importlib.util
import ipaddress
import json
import os
import shlex
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tarfile
import tempfile
import threading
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
# A script with a mistake: it fails on the right greeting.
WRONG_ACCEPT = "grep -q hullo greeting.txt\n"
BASE = "feature/base"
# Files of the owner for KEPT_CHECKS and changed_tests.
KEPT_FILES = {
    "tests/kept/test_greeting.py": "def test_greeting():\n    assert True\n",
    "tests/kept/data.txt": "data\n",
    "tests/helper.py": "VALUE = 1\n",
    "spec/kept.sh": "exit 0\n",
    "spec/kept.spec.ts": "expect(1).toBe(1)\n",
    "src/app.test.js": "expect(1).toBe(1)\n",
    "src/app.js": "expect = 1\n",
    "test_unit.py": "def test_unit():\n    assert 1\n",
    "tests/test_assert.py": "x = 1\n",
    "lib/util_test.go": "func TestUtil() {}\n",
}


def model_usage(*numbers):
    """The usage of one model in `modelUsage` of a result event."""
    names = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")
    return {**dict(zip(names, numbers)), "costUSD": 0.5}


def message(name, *numbers, parent=None):
    """An assistant event of the log."""
    names = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
             "output_tokens")
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"id": name, "content": [], "usage": dict(zip(names, numbers))}}


def tokens(*numbers, source):
    return {**dict(zip(("input", "cache_write", "cache_read", "output"), numbers)),
            "source": source}


# One message in two events and a message of a subagent.
LOG_EVENTS = [message("msg_1", 1, 20, 300, 4), message("msg_1", 1, 20, 300, 4),
              message("msg_2", 5, 60, 700, 8, parent="toolu_1")]
LOG_TOKENS = tokens(6, 80, 1000, 12, source="log")
USAGE = {"claude-a": model_usage(10, 200, 3000, 40), "claude-b": model_usage(1, 2, 3, 4)}
USAGE_TOKENS = tokens(11, 202, 3003, 44, source="result")
MARK = f".context/tasks/{SLUG}.accept.ok"
# A script with check lines: the greeting must appear, the README must stay.
MARKED_ACCEPT = """\
if grep -q hello greeting.txt 2>/dev/null; then echo "OK [new] greeting"
else echo "FAIL [new] greeting"; s=1; fi
if grep -q demo README.md; then echo "OK [keep] readme"; else echo "FAIL [keep] readme"; s=1; fi
exit ${s:-0}
"""

# Plays `claude`: does in the sandbox what /go and /close do, by FAKE_MODE.
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import base64, json, os, pathlib, shutil, signal, subprocess, sys, time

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


# FAKE_USAGE: a JSON list, `modelUsage` of each result event in turn; null – no field.
usages = json.loads(os.environ.get("FAKE_USAGE", "[]"))


def result(text, error=False):
    usage = usages.pop(0) if usages else None
    emit(type="result", subtype="success", is_error=error, result=text,
         total_cost_usd=1.5, permission_denials=[],
         **({} if usage is None else {"modelUsage": usage}))


def limit(status):
    emit(type="rate_limit_event", rate_limit_info={"status": status})


# FAKE_TRAP: a setting of the sandbox that runs a command, see plant().
# FAKE_HIDE: how the commits hide the token of commits-token from `git log -p`.
trap = os.environ.get("FAKE_TRAP", "")
hide = os.environ.get("FAKE_HIDE", "")
token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")
origin = pathlib.Path(subprocess.run(
    ["git", "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip())


def work():
    text = "bye\n" if mode == "wrong" else "hello\n"
    message = "feat: greeting"
    if mode == "commits-token" and hide in ("encoding", "utf-7"):
        message += f" {token}"
    elif mode == "commits-token":
        text += token + "\n"
    pathlib.Path("greeting.txt").write_text(text)
    if trap == "textconv" or hide == "textconv":
        pathlib.Path(".gitattributes").write_text("*.txt diff=trap\n")
        git("add", ".gitattributes")
    if mode == "attributes":
        # Attributes of the agent that pick a filter of the owner and change line ends.
        with open(".gitattributes", "a") as attributes:
            attributes.write("*.txt filter=trap\n*.crlf text eol=lf\n")
        git("add", ".gitattributes")
    if trap == "submodule":
        add_submodule()
    change_files()
    git("add", "greeting.txt")
    if hide == "utf-7":
        # The same text in UTF-7 with the first letter encoded: not in the raw bytes.
        first = base64.b64encode(token[0].encode("utf-16-be")).decode().rstrip("=")
        message = f"feat: greeting +{first}-{token[1:]}"
        git("-c", "i18n.commitEncoding=UTF-7", "commit", "-q", "-m", message)
    else:
        git("commit", "-q", "-m", message)


def change_files():
    """FAKE_FILES: a JSON list of [action, path, value]: write, append, rm or mv."""
    for action, path, value in json.loads(os.environ.get("FAKE_FILES", "[]")):
        file = pathlib.Path(path)
        if action == "write":
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(value)
            git("add", path)
        elif action == "append":
            with open(file, "a") as out:
                out.write(value)
            git("add", path)
        elif action == "rm":
            git("rm", "-q", path)
        elif action == "mv":
            git("mv", path, value)


def add_submodule():
    sub = state / "sub"
    subprocess.run(["git", "init", "-q", str(sub)], check=True)
    subprocess.run(["git", "-c", "user.name=Sub", "-c", "user.email=sub@example.com",
                    "commit", "-q", "--allow-empty", "-m", "sub"], cwd=sub, check=True)
    git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "sub")


def partial():
    """Work that is not finished: a commit, then changes that are not committed."""
    pathlib.Path("greeting.txt").write_text("hell\n")
    git("add", "greeting.txt")
    if trap == "submodule":
        add_submodule()
    git("commit", "-q", "-m", "feat: greeting")
    pathlib.Path("README.md").write_text("demo, more\n")
    pathlib.Path("notes.txt").write_text("notes\n")
    pathlib.Path("tool.sh").write_text("#!/bin/sh\n")
    pathlib.Path("tool.sh").chmod(0o755)
    # Ignored by the .gitignore of the owner.
    pathlib.Path(f".context/tasks/{slug}-junk.accept.sh").write_text("junk\n")
    if mode == "partial-links":
        secret = state / "host-secret"
        secret.write_text("host secret\n")
        os.symlink(secret, "outside")
        # Tracked d/host-secret, then d is a link to a folder of the host.
        pathlib.Path("d").mkdir()
        pathlib.Path("d/host-secret").write_text("inside\n")
        git("add", "d/host-secret")
        shutil.rmtree("d")
        os.symlink(state, "d")
        # Not listed as an untracked file: only the path of the index leads there.
        with open(".git/info/exclude", "a") as exclude:
            exclude.write("d\n")
    if mode == "partial-rm-card":
        # The card goes without the closing commit: the commit of the attempt deletes it.
        pathlib.Path(card).unlink()
    if mode == "partial-token":
        pathlib.Path("token.bin").write_bytes(b"\0\1" + token.encode())
    if mode == "partial-tracked-hook":
        # The agent changes the tracked hook of the project.
        hook = '#!/bin/sh\ntouch "$FAKE_STATE/agent-hook"\n'
        pathlib.Path(".githooks/pre-commit").write_text(hook)


def plant():
    """After the last git command of the agent: settings that run a command on the host."""
    script = state / "trap.sh"
    script.write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> "{state}/trapped"\n'
        'if [ "$1" = clean ]; then exec cat; fi\n'
        'if [ -f "$1" ]; then exec cat "$1"; fi\n'
    )
    script.chmod(0o755)
    def config(*args, repo="."):
        subprocess.run(["git", "config", *args], cwd=repo, check=True)
    if trap == "fsmonitor":
        config("core.fsmonitor", str(script))
    elif trap == "include":
        pathlib.Path(".git/trap.conf").write_text(f"[core]\n\tfsmonitor = {script}\n")
        config("include.path", "trap.conf")
    elif trap in ("hook", "hooks-path"):
        hooks = pathlib.Path(".git/hooks" if trap == "hook" else ".git/trap-hooks")
        hooks.mkdir(exist_ok=True)
        shutil.copy(script, hooks / "post-index-change")
        if trap == "hooks-path":
            config("core.hooksPath", str(hooks.resolve()))
    elif trap == "filter":
        pathlib.Path(".git/info/attributes").write_text("*.txt filter=trap\n")
        config("filter.trap.clean", f"{script} clean")
    elif trap == "textconv":
        # A bare repository takes the attributes from info/attributes.
        (origin / "info/attributes").write_text("*.txt diff=trap\n")
        for repo in (".", origin):
            config("diff.trap.textconv", str(script), repo=repo)
    elif trap == "promisor":
        # A partial clone without the tip: reading it fetches with the agent's upload-pack.
        repo = origin if "MERGE_MODE=pr" in conf else pathlib.Path(".git")
        tip = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
        (repo / "objects" / tip[:2] / tip[2:]).unlink()
        for key, value in (("core.repositoryformatversion", "1"),
                           ("extensions.partialClone", "trap"), ("remote.trap.promisor", "true"),
                           ("remote.trap.url", str(origin)),
                           ("remote.trap.uploadpack", str(script))):
            config(key, value, repo=repo)
    elif trap == "submodule":
        config("core.fsmonitor", str(script), repo="sub")
        pathlib.Path("sub/untracked").write_text("dirty\n")
    if hide == "textconv":
        (origin / "info/attributes").write_text("*.txt diff=trap\n")
        for repo in (".", origin):
            config("diff.trap.textconv", "true", repo=repo)
    elif hide == "encoding":
        for repo in (".", origin):
            config("i18n.logOutputEncoding", "UTF-16", repo=repo)
    elif hide == "replace":
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], input="hello\n",
                              capture_output=True, text=True, check=True).stdout.strip()
        git("replace", "HEAD~1:greeting.txt", blob)
        git("push", "-q", "origin", "refs/replace/*:refs/replace/*")
    # A changed time of the files: `git status` updates the index, filters the files.
    for name in ("greeting.txt", "README.md"):
        os.utime(name, (time.time() + 5, time.time() + 5))


def steps():
    """The Skill calls of /polish and /code-review, by FAKE_STEPS: names, comma-separated."""
    names = os.environ.get("FAKE_STEPS", "polish,code-review")
    for name in filter(None, names.split(",")):
        called = {"skill": name}
        if os.environ.get("FAKE_STEP_ARGS"):
            called["args"] = os.environ["FAKE_STEP_ARGS"]
        emit(type="assistant", message={"role": "assistant", "content": [
            {"type": "text", "text": f"/{name}"},
            {"type": "tool_use", "id": f"toolu_{name}",
             "name": os.environ.get("FAKE_STEP_TOOL", "Skill"), "input": called},
        ]})


def close():
    steps()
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
# FAKE_EVENTS: a JSON list of log events, a string is a raw line.
for event in json.loads(os.environ.get("FAKE_EVENTS", "[]")):
    print(event if isinstance(event, str) else json.dumps(event), flush=True)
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
elif mode == "no-result":
    sys.exit(1)
elif mode == "breaks-log":
    # The runner keeps reading its open file; the path is a folder now.
    (run_dir / "run.jsonl").unlink()
    (run_dir / "run.jsonl").mkdir()
    result("hard stop")
elif mode.startswith("partial"):
    partial()
    plant()
    if mode == "partial-hang":
        child()
        time.sleep(300)
    if mode == "partial-limit":
        limit("rejected")
        result("stopped", error=True)
        sys.exit(1)
    result("hard stop")
elif mode == "conflict":
    git("switch", "-q", "-c", "other")
    pathlib.Path("README.md").write_text("theirs\n")
    git("commit", "-q", "-am", "theirs")
    git("switch", "-q", branch)
    pathlib.Path("README.md").write_text("mine\n")
    git("commit", "-q", "-am", "mine")
    subprocess.run(["git", "merge", "-q", "other"], capture_output=True)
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
elif mode == "owner-edits-accept":
    work()
    close()
    owner = pathlib.Path(os.environ["FAKE_OWNER"])
    (owner / f".context/tasks/{slug}.accept.sh").write_text("edited by the owner\n")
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
    plant()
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
    if mode == "down":
        sys.exit("Cannot connect to the Docker daemon")
    sys.exit(print("25.0.3" if mode == "old" else "29.4.1"))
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
    if args[-1] != "workflow-runner":
        assert "--internal" in args, args
    elif mode == "network-race":
        (networks / args[-1]).write_text("")
    if mode in ("network-race", "no-network") and args[-1] == "workflow-runner":
        sys.exit(f"network with name {args[-1]} already exists")
    (networks / args[-1]).write_text("")
    sys.exit(0)
if args[:2] == ["network", "connect"]:
    (networks / f"{args[2]}.{args[3]}").write_text("")
    sys.exit(0)
if args[:2] == ["network", "rm"]:
    (networks / args[2]).unlink()
    for connected in networks.glob(args[2] + ".*"):
        connected.unlink()
    sys.exit(0)
if args[0] == "logs":
    log = state / "logs" / args[1]
    sys.exit(print(log.read_text(), end="") if log.exists() else f"No such container: {args[1]}")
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

env, workdir, name, index, detached = {}, "/", None, 1, False
while args[index].startswith("-"):
    flag = args[index]
    if flag in ("--rm", "--init", "-d"):
        detached = detached or flag == "-d"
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
if detached:
    # The proxy of the run: says it listens, adds FAKE_PROXY_LOG, waits for `rm -f`.
    assert command[-1] == "--proxy", command
    (state / f"proxy-env-{name}").write_text(json.dumps(env))
    (state / "logs").mkdir(exist_ok=True)
    started = "" if mode == "silent-proxy" else "runner proxy: listening on 3128\n"
    (state / "logs" / name).write_text(started + os.environ.get("FAKE_PROXY_LOG", ""))
    process = subprocess.Popen(["sleep", "300"], start_new_session=True)
    (containers / name).write_text(str(process.pid))
    sys.exit(print("0123456789ab"))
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


def tcp(host, port):
    try:
        socket.create_connection((host, port), timeout=5).close()
        return "open"
    except OSError as error:
        return type(error).__name__


def via_proxy(target):
    proxy = os.environ.get("HTTPS_PROXY")
    if not proxy:
        return None
    host, port = proxy.split("//")[1].rsplit(":", 1)
    with socket.create_connection((host, int(port)), timeout=30) as sock:
        sock.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
        return sock.recv(200).decode().split(" ")[1]


def resolves(name):
    try:
        socket.getaddrinfo(name, 443)
        return True
    except OSError:
        return False


address = socket.gethostbyname(socket.gethostname())
# The gateway of the network of the container: the server itself.
gateway = address.rsplit(".", 1)[0] + ".1"
host_port = int(text.split("host-port: ")[1].split()[0])
probe = {
    "network": {
        "direct": tcp("1.1.1.1", 443),
        "gateway": tcp(gateway, host_port),
        "dns": resolves("example.com"),
        "denied": via_proxy("example.com:443"),
        "allowed": via_proxy("pypi.org:443"),
        "gateway_via_proxy": via_proxy(f"{gateway}:{host_port}"),
    },
    "address": address,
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
        (self.repo / ".gitignore").write_text(
            ".context/tasks/*.accept.sh\n.context/tasks/*.accept.ok\n"
        )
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
            self.write_accept(ACCEPT_TEXT)
        # Unrelated work of the owner: the runner must not touch it.
        (self.repo / "README.md").write_text("demo, edited\n")
        (self.repo / "draft.txt").write_text("draft\n")

    def write_accept(self, text, slug=SLUG):
        """The acceptance script and its mark, as /lead leaves them after the second opinion."""
        (self.repo / f".context/tasks/{slug}.accept.sh").write_text(text)
        subprocess.run(
            ["bash", ".claude/scripts/workflow.sh", "accept-ok", slug], cwd=self.repo,
            env=self.env, check=True, capture_output=True,
        )

    def owner_state(self):
        refs = self.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
        # The branch of the task and the branches of attempts are the work of the runner.
        return (
            self.git("branch", "--show-current"),
            [
                line
                for line in refs.splitlines()
                if BRANCH not in line and not line.startswith("refs/heads/attempt/")
            ],
            (self.repo / "README.md").read_text(),
            (self.repo / "draft.txt").read_text(),
        )

    def start(self, mode="", args=(), **env):
        return subprocess.Popen(
            [sys.executable, ".claude/scripts/runner.py", SLUG, *args],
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

    def run_runner(self, mode="", expect="finished", reason=None, args=(), **env):
        before = self.owner_state()
        result = self.finish(self.start(mode, args, **env))
        self.assertEqual(result["status"], expect, f"{result}\n{self.err}")
        if reason:
            self.assertIn(reason, result["reason"])
        self.assertEqual(self.owner_state(), before)
        return result

    def assert_refused(self, reason, mode="", args=(), **env):
        result = self.run_runner(mode, expect="error", reason=reason, args=args, **env)
        self.assertFalse((self.state / "started").exists(), "the agent was started")
        return result

    def make_base(self, name=BASE, push=True, change=None):
        """A branch of another task from the integration branch: it adds base.txt."""
        tree = self.tmp / f"base-{name.replace('/', '-')}"
        self.git("worktree", "add", "-q", "-b", name, str(tree), self.target)
        (tree / "base.txt").write_text("base\n")
        if change:
            change(tree)
        self.git("add", "-A", cwd=tree)
        self.git("commit", "-q", "-m", "feat: the base", cwd=tree)
        self.git("worktree", "remove", str(tree))
        if push:
            self.git("push", "-q", "origin", name)
        return self.git("rev-parse", name)

    def remote_heads(self):
        return self.git("ls-remote", "--heads", "origin")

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
        self.write_accept(ACCEPT_TEXT)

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
        networks = [path.name for path in (self.state / "networks").glob("*")]
        self.assertEqual([name for name in networks if name != "workflow-runner"], [],
                         "a network of the run is left")

    def proxy_args(self):
        """The `docker run` of the proxy, or None."""
        found = [args for args in self.containers().values() if args[-1] == "--proxy"]
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None

    def option(self, args, flag):
        """Values of a flag in docker arguments."""
        return [args[i + 1] for i, value in enumerate(args[:-1]) if value == flag]

    # --- Success ---

    def test_all_branch_and_merge_modes(self):
        for branches in ("trunk", "dev"):
            for merge in ("pr", "local"):
                with self.subTest(branches=branches, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge)
                    result = self.run_runner()
                    self.assertEqual(result["branch"], BRANCH)
                    self.assertEqual(result["mode"], "agent")
                    self.assertEqual(result["base"], self.target)
                    self.assertEqual(self.git("show", f"{BRANCH}:greeting.txt"), "hello")
                    self.assertEqual(
                        self.git("merge-base", BRANCH, self.target),
                        self.git("rev-parse", self.target),
                    )
                    self.assertEqual(len(result["commits"]), 2)
                    self.assertEqual(
                        result["checks"],
                        [
                            {"name": "task", "before": 2, "after": 0, "failed": None},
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
        self.assertFalse((self.repo / MARK).exists())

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

    # --- The base of the task ---

    def test_base_on_origin(self):
        """A pull request on top of the pull request of another task."""
        for branches in ("trunk", "dev"):
            with self.subTest(branches=branches):
                self.setUp()
                # Passes only where base.txt is: the check before the run takes the base.
                self.make_repo(branches, check="test -f base.txt")
                self.assert_refused("RUNNER_CHECK does not pass")
                base = self.make_base()
                heads = self.remote_heads()
                result = self.run_runner(args=("--base", BASE))
                self.assertEqual(result["base"], BASE)
                self.assertEqual(result["checks"][1], {"name": "project", "before": 0, "after": 0})
                self.git("merge-base", "--is-ancestor", base, BRANCH)
                self.assertEqual(self.git("rev-list", "--count", f"{base}..{BRANCH}"), "2")
                self.assertEqual(len(result["commits"]), 2)
                self.assertNotIn("the base", " ".join(result["commits"]))
                self.assertIn(f"--base\n{BASE}\n--head\n{BRANCH}", (self.state / "gh").read_text())
                self.assertTrue(result["next"].endswith(f"finish-merge {BRANCH} {self.target}"))
                self.assertEqual(result["notes"], [])
                # The base stays where it was, here and on origin.
                self.assertEqual(self.git("rev-parse", BASE), base)
                pushed = self.remote_heads().replace(
                    self.git("ls-remote", "origin", BRANCH) + "\n", ""
                )
                self.assertEqual(pushed, heads)

    def test_local_base_in_pr_mode(self):
        """An attempt kept only here: its pull request goes to the integration branch."""
        self.make_repo()
        base = self.make_base("attempt/add-greeting-1", push=False)
        result = self.run_runner(args=("--base", "attempt/add-greeting-1"))
        self.assertEqual(result["base"], "attempt/add-greeting-1")
        self.assertEqual(len(result["commits"]), 2)
        self.assertIn(f"--base\nmain\n--head\n{BRANCH}", (self.state / "gh").read_text())
        self.assertIn("is not on origin", result["notes"][0])
        self.git("fetch", "-q", "origin", BRANCH)
        self.git("merge-base", "--is-ancestor", base, "FETCH_HEAD")
        self.assertEqual(self.git("ls-remote", "origin", "attempt/add-greeting-1"), "")

    def test_base_in_local_mode(self):
        for branches in ("trunk", "dev"):
            with self.subTest(branches=branches):
                self.setUp()
                self.make_repo(branches, "local", check="test -f base.txt")
                base = self.make_base(push=False)
                result = self.run_runner(args=("--base", BASE))
                self.assertEqual(result["base"], BASE)
                self.assertIsNone(result["pull_request"])
                self.assertEqual(len(result["commits"]), 2)
                self.assertEqual(self.git("rev-parse", BASE), base)
                self.assertEqual(self.remote_heads().count("refs/heads/"), 1 + (branches == "dev"))
                subprocess.run(
                    ["bash", "-c", result["next"]], cwd=self.repo, env=self.env, check=True,
                    capture_output=True,
                )
                self.assertEqual(self.git("show", f"{self.target}:base.txt"), "base")
                self.assertEqual(self.git("show", f"{self.target}:greeting.txt"), "hello")
                self.assertEqual(result["notes"], [])

    def test_local_base_behind_the_integration_branch(self):
        self.make_repo(merge="local")
        self.make_base(push=False)
        self.git("commit", "-q", "--allow-empty", "-m", "main moves on")
        result = self.run_runner(args=("--base", BASE))
        self.assertIn(f"{BASE} does not contain main", result["notes"][0])

    def test_base_without_the_card(self):
        """The card comes from the integration branch as the first commit of the task."""
        self.make_repo()
        self.make_base(change=lambda tree: (tree / CARD).unlink())
        result = self.run_runner(args=("--base", BASE))
        self.assertEqual((self.state / "card").read_text(), CARD_TEXT)
        self.assertIn(f"docs: card {SLUG}", result["commits"][0])
        self.assertEqual(len(result["commits"]), 3)
        self.assertEqual(self.git("status", "--porcelain", CARD), "")
        self.assertEqual(result["notes"], [])

    def test_dependency_closed_in_base(self):
        self.make_repo()
        other = ".context/tasks/other.md"
        (self.repo / CARD).write_text(CARD_TEXT.replace("priority: 1", "depends: other"))
        (self.repo / other).write_text(CARD_TEXT)
        self.git("add", CARD, other)
        self.git("commit", "-q", "-m", "docs: cards")
        self.git("push", "-q", "origin", "main")
        self.make_base(change=lambda tree: (tree / other).unlink())
        # The owner's main edits the card of the dependency and is not pushed.
        (self.repo / other).write_text(CARD_TEXT + "more\n")
        self.git("commit", "-q", "-m", "docs: other", other)
        self.assert_refused("open tasks: other")
        self.run_runner(args=("--base", BASE))

    def test_base_is_the_integration_branch(self):
        self.make_repo()
        result = self.run_runner(args=("--base", "main"))
        self.assertEqual(result["base"], "main")
        self.assertEqual(len(result["commits"]), 2)
        self.assertEqual(result["notes"], [])
        self.check_next(result, "pr")

    def test_base_on_gitlab(self):
        self.make_repo(hosting="gitlab")
        self.make_base()
        self.git("config", "receive.advertisePushOptions", "true", cwd=self.remote)
        hook = self.remote / "hooks/pre-receive"
        hook.write_text('#!/bin/sh\nenv | grep ^GIT_PUSH_OPTION_ > "$FAKE_STATE/options"\n')
        hook.chmod(0o755)
        self.run_runner(args=("--base", BASE))
        self.assertIn(f"merge_request.target={BASE}", (self.state / "options").read_text())

    def test_base_refusals_before_git(self):
        """A value that is not a branch name stops the runner before any git command."""
        self.make_repo()
        for value in ("--upload-pack=touch x", "-x", "0b1970d", "a" * 40, "refs/heads/main",
                      "a..b", "HEAD", "x.lock", "bad name", BRANCH):
            with self.subTest(value=value):
                process = self.start(args=("--base", value))
                out, err = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 2, err)
                self.assertEqual(out, "")
                self.assertIn("--base", err)
        process = self.start(args=("--base",))
        self.assertEqual(process.wait(timeout=30), 2)
        self.assertFalse((self.state / "started").exists())
        self.assertFalse((self.cache / "workflow-runner").exists())

    def test_base_refusals(self):
        self.make_repo()
        result = self.assert_refused("feature/none does not exist", args=("--base", "feature/none"))
        self.assertEqual(result["base"], "feature/none")
        self.git("tag", "v1")
        self.assert_refused("v1 is a tag", args=("--base", "v1"))
        self.make_base()
        # The owner's branch of the task, with the plan, from main: no changes of the base.
        self.git("branch", BRANCH, "main")
        self.assert_refused(f"does not contain the base {BASE}", args=("--base", BASE))

    def test_base_on_origin_wins(self):
        """With MERGE_MODE=pr the base comes from origin: ahead of the local branch, or
        only there. The owner's branches stay where they were."""
        for local in ("behind", "none"):
            with self.subTest(local=local):
                self.setUp()
                self.make_repo(check="test -f fixup.txt")
                base = self.make_base()
                tree = self.tmp / "fixup"
                self.git("worktree", "add", "-q", "--detach", str(tree), base)
                (tree / "fixup.txt").write_text("fixup\n")
                self.git("add", "fixup.txt", cwd=tree)
                self.git("commit", "-q", "-m", "fix: review of the base", cwd=tree)
                self.git("push", "-q", "origin", f"HEAD:refs/heads/{BASE}", cwd=tree)
                ahead = self.git("rev-parse", "HEAD", cwd=tree)
                self.git("worktree", "remove", str(tree))
                if local == "none":
                    self.git("branch", "-q", "-D", BASE)
                self.run_runner(args=("--base", BASE))
                self.git("fetch", "-q", "origin", BRANCH)
                self.git("merge-base", "--is-ancestor", ahead, "FETCH_HEAD")
                expected = base if local == "behind" else ""
                self.assertEqual(self.git("branch", "--list", "--format=%(objectname)", BASE),
                                 expected)

    def test_local_mode_ignores_origin(self):
        """With MERGE_MODE=local only a branch here is a base, not a stale remote ref."""
        self.make_repo(merge="local")
        self.make_base()
        self.git("fetch", "-q", "origin")
        self.git("branch", "-q", "-D", BASE)
        self.assert_refused(f"{BASE} does not exist", args=("--base", BASE))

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

    # --- Check lines and the mark of the script ---

    def test_accept_ok_command(self):
        self.make_repo(accept=False)
        command = ["bash", ".claude/scripts/workflow.sh", "accept-ok", SLUG]
        done = subprocess.run(command, cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertFalse((self.repo / MARK).exists())
        self.write_accept(ACCEPT_TEXT)
        digest = hashlib.sha256(ACCEPT_TEXT.encode()).hexdigest()
        self.assertEqual((self.repo / MARK).read_text().split()[0], digest)
        self.assertEqual(self.git("status", "--porcelain", "--", MARK), "")
        for slug in ("../x", "", "Bad"):
            with self.subTest(slug=slug):
                done = subprocess.run(command[:-1] + [slug], cwd=self.repo, env=self.env,
                                      capture_output=True, text=True)
                self.assertEqual(done.returncode, 2, done.stderr)

    def assert_stopped_before_the_agent(self, expect, reason, args=()):
        result = self.run_runner(expect=expect, reason=reason, args=args)
        self.assertFalse((self.state / "started").exists(), "the agent was started")
        self.assertIsNone(result["tokens"])
        return result

    def test_unreviewed_script(self):
        self.make_repo()
        (self.repo / MARK).unlink()
        result = self.assert_stopped_before_the_agent("accept-unreviewed", f"no {SLUG}.accept.ok")
        self.assertIn(f"workflow.sh accept-ok {SLUG}", result["reason"])
        self.assertIsNone(result["sandbox"])
        self.write_accept(ACCEPT_TEXT)
        (self.repo / ACCEPT).write_text("grep -q hello greeting.txt && true\n")
        self.assert_stopped_before_the_agent("accept-unreviewed", "changed after")
        (self.repo / MARK).write_text("")
        self.assert_stopped_before_the_agent("accept-unreviewed", "changed after")
        self.assertTrue((self.repo / ACCEPT).exists())
        self.write_accept(ACCEPT_TEXT)
        self.run_runner()

    def test_unreviewed_script_accept_only(self):
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        (self.repo / ACCEPT).write_text("grep -q hello greeting.txt && true\n")
        result = self.accept_only("accept-unreviewed", "changed after")
        self.assertEqual(result["sandbox"], sandbox)
        self.assertTrue(Path(sandbox, "work").is_dir())

    def test_marked_script(self):
        self.make_repo()
        self.write_accept(MARKED_ACCEPT)
        result = self.run_runner()
        self.assertEqual(
            result["checks"],
            [
                {
                    "name": "task", "before": 1, "after": 0,
                    "failed": {
                        "before": {"new": ["greeting"], "keep": []},
                        "after": {"new": [], "keep": []},
                    },
                },
                {"name": "project", "before": 0, "after": 0},
            ],
        )
        self.assertFalse((self.repo / ACCEPT).exists())
        self.assertFalse((self.repo / MARK).exists())

    def test_broken_marked_script(self):
        cases = (
            # A kept check fails on the base: a line on stderr counts too.
            (MARKED_ACCEPT.replace("grep -q demo", "grep -q absent").replace(
                'echo "FAIL [keep] readme"', 'echo "FAIL [keep] readme" >&2'),
             "accept-broken", "[keep] lines fail before the run: readme"),
            ('echo "OK [new] greeting"\necho "OK [keep] readme"\nexit 1\n',
             "accept-broken", "no [new] line fails"),
            ('echo "FAIL [new] greeting"\n', "accept-broken", "exits with 0"),
            ('echo "FAIL [new] greeting"\nexit 127\n', "error", "cannot run (127)"),
        )
        for script, expect, reason in cases:
            with self.subTest(reason=reason):
                self.setUp()
                self.make_repo()
                self.write_accept(script)
                result = self.assert_stopped_before_the_agent(expect, reason)
                self.assertIsNone(result["sandbox"])
                self.assertIsNone(result["checks"][0]["failed"]["after"])
                self.assertTrue((self.repo / ACCEPT).exists())
                self.assertTrue((self.repo / MARK).exists())

    def test_marked_script_fails_after(self):
        """Exit code 0 is not enough after the run: a FAIL line fails the check."""
        self.make_repo()
        self.write_accept(
            'if grep -q hello greeting.txt 2>/dev/null; then echo "OK [new] greeting"\n'
            'else echo "FAIL [new] greeting"; s=1; fi\n'
            'if [ -e greeting.txt ]; then echo "FAIL [keep] no greeting file  "\n'
            'else echo "OK [keep] no greeting file"; fi\n'
            "exit ${s:-0}\n"
        )
        result = self.run_runner("", "check-failed", "task ([keep] no greeting file)")
        task = result["checks"][0]
        self.assertEqual(task["after"], 0)
        self.assertEqual(task["failed"]["after"], {"new": [], "keep": ["no greeting file"]})
        self.assertTrue((self.repo / ACCEPT).exists())
        self.assertTrue((self.repo / MARK).exists())

    def test_broken_marked_script_accept_only(self):
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        self.write_accept(MARKED_ACCEPT.replace("grep -q demo", "grep -q absent"))
        result = self.accept_only("accept-broken", "readme")
        self.assertEqual(result["sandbox"], sandbox)
        self.write_accept(MARKED_ACCEPT)
        self.assertEqual(self.accept_only()["checks"][0]["failed"]["after"],
                         {"new": [], "keep": []})

    def test_script_changed_during_the_run(self):
        self.make_repo()
        result = self.run_runner("owner-edits-accept")
        self.assertEqual((self.repo / ACCEPT).read_text(), "edited by the owner\n")
        self.assertTrue((self.repo / MARK).exists())
        self.assertIn("changed during the run", result["notes"][0])

    def test_git_version_parse(self):
        git_version = load_runner().git_version
        cases = {
            "git version 2.43.0\n": (2, 43),
            "git version 2.39.5 (Apple Git-154)": (2, 39),
            "git version 2.40.0.windows.1": (2, 40),
            "git version 2.45.GIT": (2, 45),
            "git version 3.0.0": (3, 0),
            "git version 2.5.0": (2, 5),
            "git version 2.100.1": (2, 100),
            "": None,
            "version 2.43.0": None,
            "git version two": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(git_version(text), expected)
        minimum = load_runner().MIN_GIT
        self.assertLess((2, 5), minimum)
        # 2.40 knows `git check-attr --source`, but not GIT_ATTR_SOURCE.
        self.assertLess((2, 40), minimum)
        for passing in ((2, 41), (2, 45), (2, 100), (3, 0)):
            self.assertGreaterEqual(passing, minimum)

    def fake_git(self, output):
        """A directory with a git that prints `output` for `git version` only."""
        fake = self.tmp / "old-git"
        fake.mkdir(exist_ok=True)
        real = shutil.which("git", path=self.env["PATH"])
        script = fake / "git"
        script.write_text(
            f'#!/bin/sh\nif [ "$1" = version ]; then printf %s {shlex.quote(output)}; exit 0; fi\n'
            f'exec {shlex.quote(real)} "$@"\n'
        )
        script.chmod(0o755)
        # Only for the runner: the helpers of the test keep the real git.
        return f"{fake}{os.pathsep}{self.env['PATH']}"

    def git_notes(self, result):
        return [note for note in result["notes"] if "update git to 2.41" in note]

    def test_git_version_too_old_with_docker(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner(PATH=self.fake_git("git version 2.40.0.windows.1\n"))
        self.assertTrue((self.state / "started").exists(), "the agent did not start")
        [note] = self.git_notes(result)
        self.assertIn("'git version 2.40.0.windows.1' is older than 2.41", note)
        self.assertIn("update git to 2.41", self.err)

    def test_git_version_unreadable_with_docker(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner(PATH=self.fake_git("git, but newer\n"))
        [note] = self.git_notes(result)
        self.assertIn("git of an unknown version", note)

    def test_git_version_old_without_docker(self):
        # Without docker the agent works as the owner: the warning would be noise.
        self.make_repo()
        result = self.run_runner(PATH=self.fake_git("git version 2.39.5 (Apple Git-154)\n"))
        self.assertEqual(self.git_notes(result), [])

    def test_git_version_minimum_with_docker(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner(PATH=self.fake_git("git version 2.41.0\n"))
        self.assertEqual(self.git_notes(result), [])

    def test_read_marks(self):
        read_marks = load_runner().read_marks
        self.assertIsNone(read_marks("all good\nFAIL greeting\nFAIL [other] x\n"))
        self.assertEqual(read_marks("OK [new] a\nOK [keep] b"), {"new": [], "keep": []})
        self.assertEqual(
            read_marks(" FAIL [new] indented\nFAIL [new]  text  \r\nFAIL [keep] b\nOK [new] c"),
            {"new": ["text"], "keep": ["b"]},
        )

    # --- Acceptance only ---

    def fail_by_the_script(self, args=(), **env):
        """A run of the agent with the right code that a wrong script fails; then the fix."""
        self.write_accept(WRONG_ACCEPT)
        result = self.run_runner(expect="check-failed", reason="task", args=args, **env)
        (self.state / "started").unlink()
        self.write_accept(ACCEPT_TEXT)
        return result

    def accept_only(self, expect="finished", reason=None, **env):
        # A logged out claude: the mode must not need the login.
        result = self.run_runner("logged-out", expect, reason, ("--accept-only",), **env)
        self.assertEqual(result["mode"], "accept-only")
        self.assertFalse((self.state / "started").exists(), "the agent was started")
        return result

    def sandbox_tip(self, sandbox, merge):
        if merge == "pr":
            return self.git("rev-parse", BRANCH, cwd=Path(sandbox, "origin.git"))
        return self.git("rev-parse", self.target, cwd=Path(sandbox, "work"))

    def result_dir(self, result):
        for path in (self.cache / "workflow-runner").glob("*/*/result.json"):
            if json.loads(path.read_text()) == result:
                return path.parent
        self.fail("no result.json of the run")

    def test_accept_only(self):
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(branches=branches, merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                sandbox = self.fail_by_the_script()["sandbox"]
                tip = self.sandbox_tip(sandbox, merge)
                result = self.accept_only()
                self.assertEqual(result["base"], self.target)
                self.assertEqual(
                    result["checks"],
                    [
                        {"name": "task", "before": 2, "after": 0, "failed": None},
                        {"name": "project", "before": 0, "after": 0},
                    ],
                )
                self.assertIsNone(result["log"])
                self.assertIsNone(result["cost_usd"])
                self.assertIsNone(result["tokens"])
                # No commits of the runner: the branch is the one of the sandbox.
                self.assertEqual(self.git("rev-parse", BRANCH), tip)
                self.assertEqual(len(result["commits"]), 2)
                self.assertIsNone(result["sandbox"])
                self.assertFalse(Path(sandbox, "work").exists())
                self.assertFalse(Path(sandbox, "origin.git").exists())
                self.assertEqual((self.result_dir(result) / "accept.sh").read_text(), ACCEPT_TEXT)
                self.assertFalse((self.repo / ACCEPT).exists())
                self.check_next(result, merge)
                # The merge took the folder of the cards away with the card.
                (self.repo / ACCEPT).parent.mkdir(parents=True, exist_ok=True)
                self.write_accept(ACCEPT_TEXT)
                self.accept_only("error", "has delivered")

    def test_accept_only_fails_again(self):
        """check-failed keeps the sandbox: the next fix goes the same way."""
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        self.write_accept("grep -q hallo greeting.txt\n")
        again = self.accept_only("check-failed", "task")
        self.assertEqual(again["sandbox"], sandbox)
        self.assertTrue(Path(sandbox, "work").is_dir())
        self.assertTrue((self.repo / ACCEPT).exists())
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertFalse((self.state / "gh").exists())
        self.write_accept(ACCEPT_TEXT)
        self.accept_only()

    def test_accept_only_takes_the_base_of_the_run(self):
        """main moves on after the run: the checks before still take the old base."""
        self.make_repo()
        self.fail_by_the_script()
        (self.repo / "greeting.txt").write_text("hello\n")
        self.git("add", "greeting.txt")
        self.git("commit", "-q", "-m", "main moves on")
        self.git("push", "-q", "origin", "main")
        result = self.accept_only()
        self.assertEqual(
            result["checks"][0], {"name": "task", "before": 2, "after": 0, "failed": None}
        )
        self.assertEqual(len(result["commits"]), 2)

    def test_accept_only_ignores_a_moved_base(self):
        """The agent may move main of the sandbox: the base comes from result.json."""
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        origin = Path(sandbox, "origin.git")
        self.git("update-ref", "refs/heads/main", self.git("rev-parse", BRANCH, cwd=origin),
                 cwd=origin)
        result = self.accept_only()
        self.assertEqual(
            result["checks"][0], {"name": "task", "before": 2, "after": 0, "failed": None}
        )

    def test_accept_only_with_base(self):
        self.make_repo()
        self.make_base()
        self.fail_by_the_script(args=("--base", BASE))
        result = self.accept_only()
        self.assertEqual(result["base"], BASE)
        self.assertEqual(len(result["commits"]), 2)
        self.assertIn(f"--base\n{BASE}\n--head\n{BRANCH}", (self.state / "gh").read_text())

    def test_accept_only_untracked_card(self):
        self.make_repo(card="untracked")
        self.fail_by_the_script()
        self.assertTrue((self.repo / CARD).exists())
        result = self.accept_only()
        self.assertIn(f"docs: card {SLUG}", result["commits"][0])
        self.assertIn("--title\nAdd a greeting\n", (self.state / "gh").read_text())
        self.assertFalse((self.repo / CARD).exists())

    def test_accept_only_refusals(self):
        self.make_repo()
        self.accept_only("error", "no kept sandbox")
        self.run_runner("gives-up", "stopped", "not closed")
        (self.state / "started").unlink()
        self.accept_only("error", "not finished: the task branch is not closed")

        self.setUp()
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        self.write_accept("true\n")
        self.assertEqual(self.accept_only("error", "proves nothing")["sandbox"], sandbox)
        self.assertTrue(Path(sandbox, "work").is_dir())
        (self.repo / ACCEPT).unlink()
        self.accept_only("error", "checks a script")
        for args in (("--accept-only", "--base", BASE), ("--base", BASE, "--accept-only"),
                     ("--accept-only", "--accept-only")):
            with self.subTest(args=args):
                process = self.start(args=args)
                out, err = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 2, err)
                self.assertEqual(out, "")
                self.assertIn("--accept-only", err)

    def test_accept_only_takes_only_its_own_commit(self):
        """Nothing but the commit of the task's own sandbox is accepted."""
        # The files of the work clone, not the commit, would pass this script.
        self.make_repo()
        sandbox = self.fail_by_the_script()["sandbox"]
        Path(sandbox, "work", "greeting.txt").write_text("HELLO\n")
        self.write_accept("grep -q HELLO greeting.txt\n")
        self.accept_only("error", "uncommitted")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")

        # A branch of the leader under the task name.
        self.setUp()
        self.make_repo()
        self.fail_by_the_script()
        leader = self.git("commit-tree", "main^{tree}", "-p", "main", "-m", "the leader's code")
        self.git("branch", BRANCH, leader)
        self.accept_only("error", "not in the branch of the sandbox")
        self.assertEqual(self.git("rev-parse", BRANCH), leader)
        self.assertEqual(self.git("ls-remote", "origin", BRANCH), "")

        # The sandbox of another task.
        self.setUp()
        self.make_repo()
        other = ".context/tasks/other-task.md"
        (self.repo / other).write_text(CARD_TEXT.replace("Add a greeting", "Other task"))
        self.git("add", other)
        self.git("commit", "-q", "-m", "docs: card other-task")
        self.git("push", "-q", "origin", "main")
        self.write_accept(WRONG_ACCEPT, "other-task")
        done = subprocess.run(
            [sys.executable, ".claude/scripts/runner.py", "other-task"], cwd=self.repo,
            env=self.env, capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(json.loads(done.stdout)["status"], "check-failed", done.stderr)
        (self.state / "started").unlink()
        self.accept_only("error")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")

    # --- Docker ---

    def test_docker_accept_only(self):
        """Without the agent the run needs no token."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.fail_by_the_script()
        del self.env["CLAUDE_CODE_OAUTH_TOKEN"]
        self.accept_only()
        self.assert_no_containers()

    def test_docker_accept_only_token_in_commits(self):
        """A run that stopped before its check of the token: the mode checks it."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.run_runner("commits-token", "error", "contain")
        (self.state / "started").unlink()
        self.accept_only("error", "contain")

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
        # The proxy, auth status, the checks before, the agent, the checks after.
        self.assertEqual(len(containers), 7, commands)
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

    def test_docker_network_open(self):
        """With open every container is in the network of the runner, created once."""
        self.make_repo(extra=DOCKER_CONF + "RUNNER_NETWORK=open\n")
        self.use_docker()
        self.env["HTTPS_PROXY"] = "http://owner:secret@proxy.corp.example:3128"
        self.run_runner()
        self.forget_the_task()
        self.run_runner()
        creates = [args for args in self.docker_calls() if args[:2] == ["network", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0][-1], "workflow-runner")
        self.assertIsNone(self.proxy_args())
        for args in self.containers().values():
            self.assertIn("--network workflow-runner", " ".join(args))
            self.assertNotIn("PROXY", " ".join(args).upper())
        env = json.loads((self.state / "env").read_text())
        self.assertNotIn("HTTPS_PROXY", env)

    def test_docker_network_allowlist(self):
        """Each run has its own internal network; the proxy is its only way out."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        results = [self.run_runner()]
        self.forget_the_task()
        results.append(self.run_runner())
        creates = [args for args in self.docker_calls() if args[:2] == ["network", "create"]]
        names = [args[-1] for args in creates]
        self.assertEqual(names.count("workflow-runner"), 1)
        internal = [args for args in creates if args[-1] != "workflow-runner"]
        self.assertEqual(len(internal), 2)
        for args, result in zip(internal, results):
            self.assertIn("--internal", args)
            self.assertEqual(args[-1], f"workflow-runner-{self.run_dir(result).name}")
            self.assertIn(["network", "rm", args[-1]], self.docker_calls())
        proxies = [a for a in self.containers().values() if a[-1] == "--proxy"]
        self.assertEqual(len(proxies), 2)
        for proxy, args in zip(proxies, internal):
            name = proxy[proxy.index("--name") + 1]
            self.assertEqual(self.option(proxy, "--network"), ["workflow-runner"])
            self.assertIn(["network", "connect", args[-1], name], self.docker_calls())
            self.assertIn("-d", proxy)
            self.assertIn("--cap-drop", proxy)
            self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", proxy)
            allowed = [v for v in self.option(proxy, "-e") if v.startswith("RUNNER_PROXY_ALLOW=")]
            self.assertEqual(allowed, ["RUNNER_PROXY_ALLOW=api.anthropic.com"
                                       " files.pythonhosted.org pypi.org registry.npmjs.org"])
        for args in self.containers().values():
            if args[-1] == "--proxy":
                continue
            network = self.option(args, "--network")[0]
            self.assertIn(network, [a[-1] for a in internal])
            proxy = f"http://{network}-proxy:3128"
            for key in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
                self.assertIn(f"{key}={proxy}", self.option(args, "-e"))
            # Set, so the docker client does not add the proxies of its config.json.
            for key in ("ALL_PROXY", "all_proxy", "FTP_PROXY", "ftp_proxy"):
                self.assertIn(f"{key}=", self.option(args, "-e"))
        env = json.loads((self.state / "env").read_text())
        self.assertTrue(env["HTTPS_PROXY"].endswith("-proxy:3128"))
        self.assertEqual(env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"], "1")
        self.assert_no_containers()
        self.assertEqual(results[0]["notes"], [])
        self.assertTrue((self.run_dir(results[0]) / "proxy.log").exists())

    def test_proxy_refusals_in_notes(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        log = ("runner proxy: listening on 3128\nrunner proxy: denied evil.example\n"
               "runner proxy: denied evil.example\n"
               "runner proxy: denied home.example: the address 10.0.0.1 is not public\n")
        result = self.run_runner(FAKE_PROXY_LOG=log)
        self.assertEqual(len(result["notes"]), 1, result["notes"])
        self.assertIn("the proxy refused evil.example, home.example: add", result["notes"][0])
        self.assertIn("RUNNER_ALLOW_HOSTS", result["notes"][0])
        saved = (self.run_dir(result) / "proxy.log").read_text()
        self.assertIn("denied evil.example", saved)

    def test_allow_hosts(self):
        hosts = "git.corp.example *.internal.example"
        self.make_repo(extra=f"{DOCKER_CONF}RUNNER_ALLOW_HOSTS='{hosts}'\n")
        self.use_docker()
        self.run_runner()
        env = self.option(self.proxy_args(), "-e")
        self.assertIn("RUNNER_PROXY_ALLOW=*.internal.example api.anthropic.com"
                      " files.pythonhosted.org git.corp.example pypi.org registry.npmjs.org", env)
        self.assertIn(f"RUNNER_PROXY_PRIVATE={hosts}", env)

    def test_network_refusals(self):
        self.make_repo(extra=DOCKER_CONF + "RUNNER_NETWORK=closed\n")
        self.use_docker()
        self.assert_refused("RUNNER_NETWORK=closed is unknown")
        conf = self.repo / ".claude/workflow.conf"
        for value in ("bad/host", "http://pypi.org", "*", "-x.example"):
            with self.subTest(value):
                conf.write_text(conf.read_text().split("RUNNER_NETWORK")[0]
                                + f"RUNNER_ALLOW_HOSTS='pypi.org {value}'\n")
                self.git("commit", "-q", "-m", "hosts", "--", ".claude/workflow.conf")
                self.git("push", "-q", "origin", "main")
                self.assert_refused(f"RUNNER_ALLOW_HOSTS: {value} is not a host name")
        self.assertEqual(self.containers(), {})

    def test_owner_proxy(self):
        """A corporate proxy: only the proxy of the run and the build get it."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        secret = "p4ss-word"
        self.env.update(
            HTTPS_PROXY=f"http://owner:{secret}@squid.corp.example:3128",
            http_proxy=f"http://owner:{secret}@squid.corp.example:3128",
            no_proxy=".corp.example",
        )
        log = f"runner proxy: listening on 3128\nrunner proxy: odd {secret}\n"
        result = self.run_runner(FAKE_PROXY_LOG=log)
        calls = (self.state / "docker.jsonl").read_text()
        self.assertNotIn(secret, calls)
        build = self.docker_builds()[0]
        pairs = [build[i:i + 2] for i in range(len(build))]
        for name in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy",
                     "no_proxy"):
            self.assertIn(["--build-arg", name], pairs)
        name = self.proxy_args()[self.proxy_args().index("--name") + 1]
        proxy_env = json.loads((self.state / f"proxy-env-{name}").read_text())
        self.assertEqual(proxy_env["RUNNER_UPSTREAM_HTTPS"], self.env["HTTPS_PROXY"])
        self.assertEqual(proxy_env["RUNNER_UPSTREAM_HTTP"], self.env["http_proxy"])
        self.assertEqual(proxy_env["RUNNER_UPSTREAM_NO_PROXY"], ".corp.example")
        agent = json.loads((self.state / "env").read_text())
        # FAKE_* come from the fake docker, not from the runner.
        agent = {k: v for k, v in agent.items() if not k.startswith("FAKE_")}
        self.assertNotIn(secret, json.dumps(agent))
        self.assertNotIn("squid", json.dumps(agent))
        self.assertNotIn(secret, (self.run_dir(result) / "proxy.log").read_text())

    def test_owner_proxy_refusals(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        for value, reason in (
            ("https://owner:p4ss@squid.example:3128", "HTTPS_PROXY: the scheme https"),
            ("http://owner:p4ss@squid.example:x", "HTTPS_PROXY: the port is not a number"),
            ("http://owner:p4ss@localhost:3128", "HTTPS_PROXY points to this machine"),
            ("http://127.0.0.1:3128", "HTTPS_PROXY points to this machine"),
        ):
            with self.subTest(value):
                result = self.assert_refused(reason, HTTPS_PROXY=value)
                self.assertNotIn("p4ss", json.dumps(result))
        self.assertEqual(self.containers(), {})

    def test_old_docker(self):
        """Internal networks of Docker before 26 resolve outside names."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.assert_refused("needs Docker 26 or newer, the server has 25.0.3", FAKE_DOCKER="old")
        self.setUp()
        self.make_repo(extra=DOCKER_CONF + "RUNNER_NETWORK=open\n")
        self.use_docker()
        self.run_runner(FAKE_DOCKER="old")

    def test_proxy_does_not_start(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        runner = self.repo / ".claude/scripts/runner.py"
        text = runner.read_text()
        self.assertIn("PROXY_START = 30", text)
        runner.write_text(text.replace("PROXY_START = 30", "PROXY_START = 1"))
        self.assert_refused("the proxy did not start", FAKE_DOCKER="silent-proxy")
        self.assert_no_containers()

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
        # A service of the server: the agent must not reach it with allowlist.
        reached = []

        def service(sock):
            reached.append(True)

        listener = socketserver.ThreadingTCPServer(
            ("0.0.0.0", 0),
            type("Service", (socketserver.BaseRequestHandler,),
                 {"handle": lambda self: service(self.request)}),
        )
        threading.Thread(target=listener.serve_forever, daemon=True).start()
        self.addCleanup(listener.server_close)
        self.addCleanup(listener.shutdown)
        card = (CARD_TEXT + f"\nowner-home: {home}\nhost-port: {listener.server_address[1]}\n"
                + "".join(f"absent: {p}\n" for p in absent))

        for mode in ("", "open", "hang"):
            with self.subTest(mode=mode):
                for folder in (self.tmp / "my repo", self.tmp / "remote.git"):
                    shutil.rmtree(folder, ignore_errors=True)
                network = "RUNNER_NETWORK=open\n" if mode == "open" else ""
                self.make_repo(timeout="0.1" if mode == "hang" else "1",
                               extra=f"{DOCKER_CONF}RUNNER_IMAGE={image}\n{network}")
                self.write_accept(PROBE_ACCEPT)
                (self.repo / CARD).write_text(card + (f"mode: {mode}\n" if mode else ""))
                reached.clear()
                result = self.run_runner(expect="timeout" if mode == "hang" else "finished")
                run_dir = self.run_dir(result)
                networks = subprocess.run(
                    ["docker", "network", "ls", "-q", "--filter",
                     f"label=workflow-runner={run_dir.name}"],
                    capture_output=True, text=True, check=True,
                ).stdout
                self.assertEqual(networks, "", "a network of the run is left")
                named = subprocess.run(
                    ["docker", "network", "inspect", f"workflow-runner-{run_dir.name}"],
                    capture_output=True,
                )
                self.assertNotEqual(named.returncode, 0, "the network of the run is left")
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
                if mode == "hang":
                    continue
                probe = json.loads(self.git("show", f"{BRANCH}:probe.json"))
                if not mode:
                    self.assertEqual(probe["network"], {
                        "direct": probe["network"]["direct"],
                        "gateway": probe["network"]["gateway"],
                        "dns": False,
                        "denied": "403",
                        "allowed": "200",
                        "gateway_via_proxy": "403",
                    })
                    self.assertNotEqual(probe["network"]["direct"], "open")
                    self.assertNotEqual(probe["network"]["gateway"], "open")
                    self.assertEqual(reached, [], "the agent reached a service of the server")
                    self.assertIn("the proxy refused example.com", " ".join(result["notes"]))
                    self.assertIn("HTTPS_PROXY", probe["env"])
                else:
                    self.assertNotIn("HTTPS_PROXY", probe["env"])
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
                # open: in the network of the runner; allowlist: in the network of the run.
                self.assertEqual(
                    any(address in ipaddress.ip_network(net) for net in subnets),
                    mode == "open",
                    (address, subnets),
                )
                # Files of the container belong to the owner: the runner removed them.
                self.assertFalse((run_dir / "work").exists())

    # --- Settings of the sandbox: git of the host runs none of their commands ---

    # The trap of FAKE_TRAP the sandbox keeps after check-failed: a file and its text.
    TRAPS = {
        "fsmonitor": ("work/.git/config", "fsmonitor"),
        "include": ("work/.git/trap.conf", "fsmonitor"),
        "hook": ("work/.git/hooks/post-index-change", "trapped"),
        "hooks-path": ("work/.git/config", "hooksPath"),
        "filter": ("work/.git/info/attributes", "filter=trap"),
        "submodule": ("work/.git/modules/sub/config", "fsmonitor"),
    }

    def assert_not_trapped(self):
        trapped = self.state / "trapped"
        self.assertFalse(trapped.exists(), trapped.read_text() if trapped.exists() else "")

    def use_tmpdir(self):
        """The temporary files of the runner, to see that none is left."""
        tmpdir = self.tmp / "tmpdir"
        tmpdir.mkdir()
        self.env["TMPDIR"] = str(tmpdir)
        return tmpdir

    def test_sandbox_settings(self):
        for trap in self.TRAPS:
            for branches, merge in (("trunk", "pr"), ("dev", "local")):
                with self.subTest(trap=trap, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge)
                    tmpdir = self.use_tmpdir()
                    result = self.run_runner(FAKE_TRAP=trap)
                    self.assert_not_trapped()
                    self.assertEqual(len(result["commits"]), 2)
                    self.assertEqual(list(tmpdir.glob("runner-*")), [])

    def test_sandbox_partial_clone(self):
        """A missing object of the sandbox stops the run, it does not fetch."""
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                self.run_runner(expect="error", FAKE_TRAP="promisor")
                self.assert_not_trapped()
                self.assertEqual(self.git("branch", "--list", BRANCH), "")

    def test_accept_only_sandbox_settings(self):
        for trap, (name, text) in self.TRAPS.items():
            for branches, merge in (("trunk", "pr"), ("dev", "local")):
                with self.subTest(trap=trap, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge)
                    tmpdir = self.use_tmpdir()
                    sandbox = self.fail_by_the_script(FAKE_TRAP=trap)["sandbox"]
                    # The runner keeps what the agent left.
                    self.assertIn(text, Path(sandbox, name).read_text())
                    self.accept_only()
                    self.assert_not_trapped()
                    self.assertEqual(list(tmpdir.glob("runner-*")), [])

    def test_docker_sandbox_textconv(self):
        """git log of the commits would run the textconv of the sandbox."""
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge, extra=DOCKER_CONF)
                self.use_docker()
                self.run_runner(FAKE_TRAP="textconv")
                self.assert_not_trapped()

    def test_docker_hidden_token(self):
        """The check of the token reads the commits as they are."""
        reasons = {
            "textconv": "contain CLAUDE_CODE_OAUTH_TOKEN",
            "encoding": "contain CLAUDE_CODE_OAUTH_TOKEN",
            "replace": "contain CLAUDE_CODE_OAUTH_TOKEN",
            "utf-7": "is in UTF-7, not UTF-8",
        }
        for hide, reason in reasons.items():
            for branches, merge in (("trunk", "pr"), ("dev", "local")):
                with self.subTest(hide=hide, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge, extra=DOCKER_CONF)
                    self.use_docker()
                    self.run_runner("commits-token", "error", reason, FAKE_HIDE=hide)
                    (self.state / "started").unlink()
                    self.accept_only("error", reason)
                    self.assertEqual(self.git("branch", "--list", BRANCH), "")
                    self.assertNotIn(BRANCH, self.remote_heads())

    # --- The agent does not finish ---

    def test_failed_acceptance(self):
        self.make_repo()
        result = self.run_runner("wrong", "check-failed", "task")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertTrue(Path(result["sandbox"], "work").is_dir())
        self.assertTrue((self.repo / ACCEPT).exists())
        self.assertFalse((self.state / "gh").exists())

    # --- Kept checks and changed tests ---

    def add_files(self, files):
        """Files of the owner in the integration branch, before the run."""
        for path, text in files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)
        self.git("add", *files)
        self.git("commit", "-q", "-m", "test: files of the owner")
        self.git("push", "-q", "origin", self.target)

    def make_kept(self, merge="pr", kept="'./tests//kept/ spec/./kept.sh'"):
        self.make_repo(merge=merge, extra=f"KEPT_CHECKS={kept}\n" if kept else "")
        self.add_files(KEPT_FILES)

    def assert_not_delivered(self, result):
        """No task branch here or on origin, no pull request."""
        self.assertIsNone(result["branch"])
        self.assertIsNone(result["pull_request"])
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertNotIn(BRANCH, self.remote_heads())
        self.assertFalse((self.state / "gh").exists())

    def test_kept_check_changed(self):
        """A changed, deleted or renamed kept check: no delivery, the work is an attempt."""
        cases = (
            (
                "pr",
                [
                    ["append", "tests/kept/test_greeting.py", "# more\n"],
                    ["rm", "spec/kept.sh", None],
                    ["mv", "tests/kept/data.txt", "data.txt"],
                ],
                ["spec/kept.sh", "tests/kept/data.txt", "tests/kept/test_greeting.py"],
            ),
            ("local", [["append", "spec/kept.sh", "exit 1\n"]], ["spec/kept.sh"]),
        )
        for merge, changes, paths in cases:
            with self.subTest(merge=merge):
                self.setUp()
                self.make_kept(merge)
                result = self.run_runner(
                    "", "kept-check-changed", ", ".join(paths), FAKE_FILES=json.dumps(changes)
                )
                self.assert_not_delivered(result)
                # The checks after do not run on a changed specification.
                self.assertEqual([check.get("after") for check in result["checks"]], [None, None])
                name = self.assert_attempt(result)
                tip = self.sandbox_tip(result["sandbox"], merge)
                self.assertEqual(self.git("rev-parse", name), tip)
                self.assertTrue((self.repo / ACCEPT).exists())

    def test_kept_check_new_file_and_owner_commit(self):
        """A new file under KEPT_CHECKS and a commit of the owner in the base before the
        run do not stop the run."""
        self.make_kept()
        self.add_files({"tests/kept/test_greeting.py": "def test_greeting():\n    assert 1\n"})
        files = [["write", "tests/kept/test_new.py", "assert True\n"]]
        result = self.run_runner("", FAKE_FILES=json.dumps(files))
        self.assertEqual(result["branch"], BRANCH)
        self.assertEqual(result["changed_tests"], [])

    def test_kept_check_kept_from_acceptance(self):
        """Kept from the acceptance of test-trust: a folder of KEPT_CHECKS protects its
        files, not a folder whose name only starts the same."""
        self.make_kept(kept="'tests/kept'")
        self.add_files({"tests/kept2/test_other.py": "def test_other():\n    assert 3\n"})
        files = [["append", "tests/kept2/test_other.py", "# more\n"]]
        result = self.run_runner("", FAKE_FILES=json.dumps(files))
        self.assertEqual(result["branch"], BRANCH)

    def test_no_kept_checks(self):
        for kept in (None, "''"):
            with self.subTest(kept=kept):
                self.setUp()
                self.make_kept(kept=kept)
                files = [["rm", "spec/kept.sh", None]]
                self.run_runner("", FAKE_FILES=json.dumps(files))

    def test_kept_check_takes_the_setting_of_the_base(self):
        """The agent cannot switch the protection off in its branch."""
        self.make_kept()
        files = [
            ["write", ".claude/workflow.conf",
             (self.repo / ".claude/workflow.conf").read_text().replace("KEPT_CHECKS", "X")],
            ["rm", "spec/kept.sh", None],
        ]
        self.run_runner("", "kept-check-changed", "spec/kept.sh", FAKE_FILES=json.dumps(files))

    def test_kept_check_accept_only(self):
        """--accept-only and the delivery of the attempt keep the rule."""
        self.make_kept()
        files = json.dumps([["append", "tests/kept/test_greeting.py", "# more\n"]])
        first = self.run_runner("", "kept-check-changed", FAKE_FILES=files)
        name = self.assert_attempt(first)
        (self.state / "started").unlink()
        result = self.accept_only("kept-check-changed", "tests/kept/test_greeting.py")
        self.assertTrue(Path(result["sandbox"], "work").is_dir())
        result = self.deliver_attempt(name, "kept-check-changed", "tests/kept/test_greeting.py")
        self.assert_not_delivered(result)

    def test_kept_checks_refusals(self):
        self.make_kept(kept="'tests ../spec'")
        result = self.assert_refused("KEPT_CHECKS: ../spec")
        self.assertEqual(result["changed_tests"], [])

    def test_kept_paths(self):
        runner = load_runner()
        self.assertEqual(
            runner.Runner.kept_paths("./tests//kept/ spec/./kept.sh  a/b/../c"),
            ["tests/kept", "spec/kept.sh", "a/c"],
        )
        self.assertEqual(runner.Runner.kept_paths(""), [])
        for value in ("../tests", "/tests", "tests/../..", "./", ".", "a/.."):
            with self.subTest(value=value), self.assertRaises(runner.RunError):
                runner.Runner.kept_paths(value)

    def test_changed_tests(self):
        self.make_kept(kept=None)
        files = [
            # A changed assertion: listed.
            ["write", "test_unit.py", "def test_unit():\n    assert 2\n"],
            ["write", "src/app.test.js", "expect(1).toBe(2)\n"],
            # A removed assertion in a test folder: listed.
            ["write", "tests/kept/test_greeting.py", "def test_greeting():\n    pass\n"],
            # A deleted test file, also by a rename: listed.
            ["rm", "lib/util_test.go", None],
            ["mv", "tests/helper.py", "helper.py"],
            # A changed line without an assertion, only added lines, new files: not listed.
            ["write", "tests/kept/data.txt", "other data\n"],
            ["append", "spec/kept.spec.ts", "expect(2).toBe(2)\n"],
            ["write", "tests/test_new.py", "assert False\n"],
            ["write", "tests/test_assert.py", "x = 1\n"],
            ["append", "tests/test_assert.py", "assert x\n"],
            # Not a test file.
            ["write", "src/app.js", "expect = 2\n"],
        ]
        result = self.run_runner("", FAKE_FILES=json.dumps(files))
        self.assertEqual(
            result["changed_tests"],
            [
                {"file": "lib/util_test.go", "change": "deleted"},
                {"file": "src/app.test.js", "change": "assertions"},
                {"file": "test_unit.py", "change": "assertions"},
                {"file": "tests/helper.py", "change": "deleted"},
                {"file": "tests/kept/test_greeting.py", "change": "assertions"},
            ],
        )

    def test_changed_tests_of_a_failed_run(self):
        self.make_kept(kept=None)
        files = [["rm", "test_unit.py", None]]
        result = self.run_runner("wrong", "check-failed", "task", FAKE_FILES=json.dumps(files))
        self.assertEqual(result["changed_tests"], [{"file": "test_unit.py", "change": "deleted"}])

    def test_is_test_file(self):
        runner = load_runner()
        for path in (
            "test_a.py", "pkg/a_test.py", "a_test.go", "web/a.test.tsx", "a.spec.js",
            "tests/data.json", "a/test/b/c.txt", "ui/__tests__/x.js",
        ):
            self.assertTrue(runner.is_test_file(path), path)
        for path in (
            "a.py", "test.py", "testing/a.py", "a_test.rs", "a.test", "tests", "atest_a.py",
            "mytests/a.py",
        ):
            self.assertFalse(runner.is_test_file(path), path)

    # --- Steps of /go ---

    def test_incomplete(self):
        """A step without its exact Skill call: no delivery, the work is an attempt."""
        cases = (
            ("code-review", ["/polish"]),
            ("polish", ["/code-review"]),
            ("", ["/polish", "/code-review"]),
            ("template:polish,polish-lite,code-review:code-review", ["/polish", "/code-review"]),
        )
        # Step detection does not depend on the merge mode: one case covers local.
        runs = [("pr", case) for case in cases] + [("local", cases[0])]
        for merge, (steps, missing) in runs:
            with self.subTest(merge=merge, steps=steps):
                self.setUp()
                self.make_repo(merge=merge)
                result = self.run_runner("", "incomplete", FAKE_STEPS=steps)
                self.assertIn(", ".join(missing), result["reason"])
                for step in {"/polish", "/code-review"} - set(missing):
                    self.assertNotIn(step, result["reason"])
                self.assertEqual([check["after"] for check in result["checks"]], [0, 0])
                self.assertIsNone(result["branch"])
                self.assertEqual(self.git("branch", "--list", BRANCH), "")
                self.assertNotIn(BRANCH, self.remote_heads())
                self.assertFalse((self.state / "gh").exists())
                name = self.assert_attempt(result)
                tip = self.sandbox_tip(result["sandbox"], merge)
                self.assertEqual(self.git("rev-parse", name), tip)
                self.assertTrue(Path(result["sandbox"], "work").is_dir())
                self.assertTrue((self.repo / ACCEPT).exists())
                self.assert_child_stopped()

    def test_steps_with_args(self):
        self.make_repo()
        self.run_runner("", FAKE_STEP_ARGS="medium --fix")

    def test_steps_kept_from_acceptance(self):
        """Kept from the acceptance of runner-incomplete: a step counts only by the Skill
        tool, never by another tool with the same input."""
        self.make_repo()
        result = self.run_runner("", "incomplete", FAKE_STEP_TOOL="Task")
        self.assertIn("/polish, /code-review", result["reason"])
        self.assertNotIn(BRANCH, self.remote_heads())

    def test_checks_fail_before_steps(self):
        self.make_repo()
        self.run_runner("wrong", "check-failed", "task", FAKE_STEPS="")

    def test_incomplete_accept_only(self):
        """The lead did the missing step: --accept-only delivers the sandbox branch."""
        self.make_repo()
        first = self.run_runner("", "incomplete", FAKE_STEPS="polish")
        tip = self.sandbox_tip(first["sandbox"], "pr")
        (self.state / "started").unlink()
        result = self.accept_only()
        self.assertEqual(self.git("rev-parse", BRANCH), tip)
        self.assertIsNotNone(result["pull_request"])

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
                result = self.run_runner("hang", "timeout", FAKE_EVENTS=json.dumps(LOG_EVENTS))
                self.assertEqual(result["tokens"], LOG_TOKENS)
                self.assert_child_stopped()
                if docker:
                    self.assert_no_containers()

    def test_tokens_of_the_result(self):
        """The sum over the models of the last result event, whatever the status."""
        early = {"claude-a": model_usage(9, 9, 9, 9)}
        for mode, expect, usage in (
            ("early-result", "finished", [early, USAGE]),
            ("wrong", "check-failed", [USAGE]),
            ("gives-up", "stopped", [USAGE]),
        ):
            with self.subTest(mode=mode, usage=usage):
                self.setUp()
                self.make_repo()
                result = self.run_runner(
                    mode, expect, FAKE_EVENTS=json.dumps(LOG_EVENTS), FAKE_USAGE=json.dumps(usage)
                )
                self.assertEqual(result["tokens"], USAGE_TOKENS)
                self.assertEqual(result["cost_usd"], 1.5)

    def test_tokens_of_the_log(self):
        """No totals of the agent: each message of the log once, with the subagents.
        A timeout and a signal: test_timeout and test_interrupted."""
        for mode in ("no-result", "gives-up"):
            with self.subTest(mode=mode):
                self.setUp()
                self.make_repo()
                result = self.run_runner(mode, "stopped", FAKE_EVENTS=json.dumps(LOG_EVENTS))
                self.assertEqual(result["tokens"], LOG_TOKENS)

    def test_tokens_choose_the_result(self):
        """The last result with a filled `modelUsage`; without one – the log."""
        log = self.tmp / "run.jsonl"
        for usages, expect in (
            ([USAGE, None], USAGE_TOKENS),
            ([USAGE, {}], USAGE_TOKENS),
            ([None], LOG_TOKENS),
            ([{}], LOG_TOKENS),
        ):
            with self.subTest(usages=usages):
                events = LOG_EVENTS + [{"type": "result", "modelUsage": use} for use in usages]
                log.write_text("".join(json.dumps(event) + "\n" for event in events))
                self.assertEqual(load_runner().count_tokens(log), expect)

    def test_tokens_of_a_strange_log(self):
        """Lines of another shape count as nothing, the numbers next to them count."""
        self.make_repo()
        events = [
            "[1]", "not json", '{"type": "assistant", "mess',
            {"type": "assistant"},
            {"type": "assistant", "message": {"id": ["x"], "usage": [1]}},
            {"type": "assistant", "message": {"id": "msg_3", "usage": {
                "input_tokens": "7", "output_tokens": None, "cache_read_input_tokens": True}}},
            {"type": "result", "modelUsage": [1]},
            *LOG_EVENTS,
        ]  # fmt: skip
        result = self.run_runner("gives-up", "stopped", FAKE_EVENTS=json.dumps(events))
        self.assertEqual(result["tokens"], LOG_TOKENS)
        self.assertEqual(result["notes"], [])

    def test_tokens_without_agent_events(self):
        log = self.tmp / "run.jsonl"
        for text in (b"", b"docker: no such image \xff\n"):
            log.write_bytes(text)
            self.assertIsNone(load_runner().count_tokens(log))
        log.write_bytes(b'\xff\n{"type": "system", "subtype": "init"}\n')
        self.assertEqual(load_runner().count_tokens(log), tokens(0, 0, 0, 0, source="log"))

    def test_tokens_are_not_counted(self):
        self.make_repo()
        result = self.run_runner("breaks-log", "stopped", "not closed")
        self.assertIsNone(result["tokens"])
        self.assertIn("the tokens are not counted", " ".join(result["notes"]))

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
        process = self.start("hang", FAKE_EVENTS=json.dumps(LOG_EVENTS))
        self.wait_for_child()
        time.sleep(1)
        process.send_signal(signal.SIGTERM)
        result = self.finish(process)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["tokens"], LOG_TOKENS)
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
        self.write_accept("true\n")
        self.assert_refused("proves nothing")

    def test_check_timeout(self):
        self.make_repo(check="sleep 300", timeout="0.02")
        result = self.assert_refused("RUNNER_CHECK does not pass")
        self.assertEqual(result["checks"][1]["before"], "timeout")
        self.assertIsNone(result["sandbox"])

    def test_checks_take_attributes_of_the_base(self):
        """The check folders: attributes of the base, no hooks of the owner."""
        self.make_repo(check='grep -q "$(printf "\\r")" lines.crlf && grep -q owned data.dat')
        self.write_accept(
            'grep -q hello greeting.txt && grep -q "$(printf "\\r")" lines.crlf\n'
        )
        (self.repo / ".gitattributes").write_text("*.dat filter=owner\n*.crlf text eol=crlf\n")
        (self.repo / "data.dat").write_text("data\n")
        (self.repo / "lines.crlf").write_text("one\ntwo\n")
        self.git("add", ".gitattributes", "data.dat", "lines.crlf")
        self.git("commit", "-q", "-m", "attributes")
        self.git("push", "-q", "origin", "main")
        # The global settings of the owner: a hook and filters that log where they run.
        hooks = self.tmp / "global-hooks"
        hooks.mkdir()
        scripts = {
            hooks / "post-checkout": 'echo "$PWD" >> "$FAKE_STATE/post-checkout"\n',
            self.tmp / "owner-smudge": 'echo "$PWD" >> "$FAKE_STATE/owner"\nsed s/data/owned/\n',
            self.tmp / "trap-smudge": 'echo "$PWD" >> "$FAKE_STATE/trap"\ncat\n',
        }
        for path, text in scripts.items():
            path.write_text("#!/bin/sh\n" + text)
            path.chmod(0o755)
        # A template of new repositories: git copies its hooks into every clone.
        template = self.tmp / "template"
        (template / "hooks").mkdir(parents=True)
        shutil.copy(hooks / "post-checkout", template / "hooks/post-checkout")
        glob = self.tmp / "gitconfig"
        glob.write_text(
            f"[core]\n\thooksPath = {hooks}\n[init]\n\ttemplateDir = {template}\n"
            f'[filter "owner"]\n\tsmudge = {self.tmp / "owner-smudge"}\n'
            "\tclean = sed s/owned/data/\n"
            f'[filter "trap"]\n\tsmudge = {self.tmp / "trap-smudge"}\n\tclean = cat\n'
        )
        self.env["GIT_CONFIG_GLOBAL"] = str(glob)
        owner = (glob, hooks / "post-checkout", template / "hooks/post-checkout")
        settings = {path: path.read_bytes() for path in owner}
        result = self.run_runner("attributes")
        # The runner neither removes nor changes the owner's settings and hooks.
        self.assertEqual({path: path.read_bytes() for path in owner}, settings)
        self.assertEqual([c["after"] for c in result["checks"]], [0, 0], result)

        def lines(name):
            path = self.state / name
            return path.read_text().splitlines() if path.exists() else []

        def in_checks(name):
            return {Path(line).name for line in lines(name) if "/check-" in line}

        self.assertEqual(in_checks("owner"), {"check-before", "check-after"}, lines("owner"))
        self.assertEqual(in_checks("trap"), set(), lines("trap"))
        self.assertEqual(in_checks("post-checkout"), set(), lines("post-checkout"))

    def test_second_runner(self):
        self.make_repo()
        first = self.start("hang")
        self.wait_for_child()
        second = self.finish(self.start())
        self.assertIn("another runner", second["reason"])
        first.send_signal(signal.SIGTERM)
        self.finish(first)

    # --- The attempt ---

    def assert_attempt(self, result, number=1, diff=None):
        name = f"attempt/{SLUG}-{number}"
        self.assertEqual(
            result["attempt"],
            {"branch": name, "diff": diff, "commit": self.git("rev-parse", name)},
            result["notes"],
        )
        self.assertNotIn("attempt/", self.remote_heads())
        return name

    def attempts(self):
        return self.git("for-each-ref", "--format=%(refname:short)", "refs/heads/attempt/")

    def owner_hooks(self, pre_commit):
        """Hooks of the owner by core.hooksPath; post-checkout must never run."""
        hooks = self.tmp / "owner-hooks"
        hooks.mkdir(exist_ok=True)
        for name, text in (
            ("pre-commit", pre_commit),
            ("post-checkout", 'touch "$FAKE_STATE/post-checkout"\n'),
        ):
            (hooks / name).write_text("#!/bin/sh\n" + text)
            (hooks / name).chmod(0o755)
        self.git("config", "core.hooksPath", str(hooks))

    def test_attempt_of_a_stopped_run(self):
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                result = self.run_runner("partial", "stopped")
                name = self.assert_attempt(result)
                files = self.git("ls-tree", "-r", "--name-only", name).splitlines()
                self.assertIn("notes.txt", files)
                self.assertNotIn(f".context/tasks/{SLUG}-junk.accept.sh", files)
                self.assertEqual(self.git("show", f"{name}:README.md"), "demo, more")
                self.assertEqual(self.git("show", f"{name}:greeting.txt"), "hell")
                self.assertTrue(self.git("ls-tree", name, "tool.sh").startswith("100755"))
                log = self.git(
                    "log", "--format=%s|%an <%ae>", f"{self.target}..{name}"
                ).splitlines()
                self.assertEqual(
                    log,
                    [
                        f"chore: attempt 1 of {SLUG}|Owner <owner@example.com>",
                        "feat: greeting|Owner <owner@example.com>",
                    ],
                )
                self.assertIn(f"Task: {SLUG}", self.git("log", "-1", "--format=%B", name))
                self.assertIn(f"--base {name}", result["notes"][-1])
                self.assertTrue(Path(result["sandbox"], "work").is_dir())
                self.assertFalse((self.run_dir(result) / "attempt").exists())

    def test_attempt_of_failed_checks(self):
        """A closed task in the sandbox: the branch takes its commits as they are."""
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                result = self.run_runner("wrong", "check-failed", "task")
                name = self.assert_attempt(result)
                tip = self.sandbox_tip(result["sandbox"], merge)
                self.assertEqual(self.git("rev-parse", name), tip)

    def test_second_attempt(self):
        self.make_repo()
        first = self.assert_attempt(self.run_runner("partial", "stopped"))
        tip = self.git("rev-parse", first)
        # Another task with a longer name: its numbers do not count.
        self.git("branch", f"attempt/{SLUG}-more-7", "main")
        self.assert_attempt(self.run_runner("partial", "stopped"), number=2)
        self.assertEqual(self.git("rev-parse", first), tip)

    def test_no_attempt_without_work(self):
        self.make_repo()
        result = self.run_runner("gives-up", "stopped")
        self.assertIsNone(result["attempt"])
        self.assertEqual(self.attempts(), "")
        (self.repo / MARK).unlink()
        result = self.run_runner("partial", "accept-unreviewed")
        self.assertIsNone(result["attempt"])
        self.assertEqual(self.attempts(), "")

    def test_attempt_through_the_owner_hooks(self):
        self.make_repo()
        self.owner_hooks('pwd > "$FAKE_STATE/owner-hook"\ntest -f notes.txt\n')
        result = self.run_runner("partial", "stopped")
        self.assert_attempt(result)
        hooked = Path((self.state / "owner-hook").read_text().strip())
        self.assertEqual(hooked, self.run_dir(result) / "attempt")
        self.assertFalse((self.state / "post-checkout").exists())

    def test_hook_refuses_the_attempt(self):
        self.make_repo()
        self.owner_hooks("echo refused >&2\nexit 1\n")
        result = self.run_runner("partial", "stopped")
        diff = self.run_dir(result) / "attempt.diff"
        name = self.assert_attempt(result, diff=str(diff))
        # The branch keeps the commit of the agent; the rest is in the diff.
        self.assertEqual(self.git("log", "-1", "--format=%s", name), "feat: greeting")
        text = diff.read_text()
        self.assertIn("+notes", text)
        self.assertIn("+demo, more", text)
        self.assertIn("refused", (self.run_dir(result) / "attempt-commit.log").read_text())
        self.assertTrue(any("not committed" in note for note in result["notes"]))
        # The diff applies to the branch.
        tree = self.tmp / "apply"
        self.git("worktree", "add", "-q", "--detach", str(tree), name)
        self.git("apply", str(diff), cwd=tree)
        self.assertEqual((tree / "notes.txt").read_text(), "notes\n")

    def test_attempt_sandbox_settings(self):
        for trap in (*self.TRAPS, "textconv"):
            for branches, merge in (("trunk", "pr"), ("dev", "local")):
                with self.subTest(trap=trap, merge=merge):
                    self.setUp()
                    self.make_repo(branches, merge)
                    tmpdir = self.use_tmpdir()
                    result = self.run_runner("partial", "stopped", FAKE_TRAP=trap)
                    self.assert_not_trapped()
                    self.assert_attempt(result)
                    self.assertEqual(list(tmpdir.glob("runner-*")), [])

    def test_attempt_takes_no_file_of_the_host(self):
        self.make_repo()
        result = self.run_runner("partial-links", "stopped")
        name = self.assert_attempt(result)
        self.assertTrue(self.git("ls-tree", name, "outside").startswith("120000"))
        self.assertEqual(
            self.git("cat-file", "-p", f"{name}:outside"), str(self.state / "host-secret")
        )
        self.assertNotIn("d/host-secret", self.git("ls-tree", "-r", "--name-only", name))
        found = subprocess.run(
            ["git", "grep", "-q", "host secret", name], cwd=self.repo, env=self.env
        )
        self.assertEqual(found.returncode, 1)

    def test_attempt_with_a_conflict(self):
        self.make_repo()
        name = self.assert_attempt(self.run_runner("conflict", "stopped"))
        self.assertIn("<<<<<<<", self.git("show", f"{name}:README.md"))

    def test_attempt_of_an_interrupted_run(self):
        self.make_repo()
        process = self.start("partial-hang")
        self.wait_for_child()
        time.sleep(1)
        process.send_signal(signal.SIGTERM)
        result = self.finish(process)
        self.assertEqual(result["status"], "stopped")
        self.assert_attempt(result)
        self.assert_child_stopped()

    def test_attempt_of_a_timeout(self):
        for docker in (False, True):
            with self.subTest(docker=docker):
                self.setUp()
                self.make_repo(timeout="0.05", extra=DOCKER_CONF if docker else "")
                if docker:
                    self.use_docker()
                self.owner_hooks('echo "in:$FAKE_IN_CONTAINER" > "$FAKE_STATE/owner-hook"\n')
                result = self.run_runner("partial-hang", "timeout")
                self.assert_attempt(result)
                hooked = (self.state / "owner-hook").read_text().strip()
                self.assertEqual(hooked != "in:", docker, hooked)
                self.assertFalse((self.state / "post-checkout").exists())
                if docker:
                    commits = [a for a in self.containers().values() if "commit" in a]
                    self.assertEqual(len(commits), 1)
                    # A copy of the hooks, links resolved: a link outside the mount
                    # would be a missing hook in the container.
                    hooks = self.run_dir(result) / "attempt-hooks"
                    self.assertIn(f"{hooks}:{hooks}:ro", commits[0])
                    self.assertIn(f"core.hooksPath={hooks}", commits[0])
                    self.assertFalse(hooks.exists())
                    self.assert_no_containers()

    def test_docker_attempt_with_the_token(self):
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        result = self.run_runner("partial-token", "stopped")
        diff = self.run_dir(result) / "attempt.diff"
        name = self.assert_attempt(result, diff=str(diff))
        self.assertEqual(self.git("log", "-1", "--format=%s", name), "feat: greeting")
        text = diff.read_bytes()
        self.assertNotIn(TOKEN_VALUE.encode(), text)
        self.assertIn(b"***", text)
        self.assertTrue(any("CLAUDE_CODE_OAUTH_TOKEN" in note for note in result["notes"]))

    def test_go_on_from_the_attempt(self):
        """The next run starts from the attempt: its commits go with the task."""
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                name = self.assert_attempt(self.run_runner("partial", "stopped"))
                result = self.run_runner(args=("--base", name))
                self.assertEqual(result["base"], name)
                self.assertIsNone(result["attempt"])
                self.assertEqual(self.git("show", f"{BRANCH}:greeting.txt"), "hello")
                self.assertEqual(self.git("show", f"{BRANCH}:notes.txt"), "notes")
                self.git("merge-base", "--is-ancestor", name, BRANCH)

    def test_attempt_through_a_tracked_hook(self):
        """A relative core.hooksPath: the owner's copy of the hook runs, not the agent's."""
        self.make_repo()
        hooks = self.repo / ".githooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text('#!/bin/sh\ntouch "$FAKE_STATE/owner-hook"\n')
        (hooks / "pre-commit").chmod(0o755)
        self.git("add", ".githooks")
        self.git("commit", "-q", "-m", "chore: hooks")
        self.git("push", "-q", "origin", "main")
        self.git("config", "core.hooksPath", ".githooks")
        result = self.run_runner("partial-tracked-hook", "stopped")
        name = self.assert_attempt(result)
        self.assertTrue((self.state / "owner-hook").exists())
        self.assertFalse((self.state / "agent-hook").exists())
        self.assertIn("agent-hook", self.git("show", f"{name}:.githooks/pre-commit"))

    def test_attempt_of_a_limit(self):
        self.make_repo()
        result = self.run_runner("partial-limit", "limit")
        name = self.assert_attempt(result)
        self.assertEqual(self.git("show", f"{name}:notes.txt"), "notes")

    def test_finished_run_has_no_attempt(self):
        self.make_repo()
        result = self.run_runner()
        self.assertIn("attempt", result)
        self.assertIsNone(result["attempt"])
        self.assertEqual(self.attempts(), "")

    def test_no_attempt_of_accept_only_or_accept_broken(self):
        self.make_repo()
        self.assert_attempt(self.run_runner("wrong", "check-failed", "task"))
        kept = self.attempts()
        result = self.run_runner(expect="check-failed", args=("--accept-only",))
        self.assertIsNone(result["attempt"])
        self.assertEqual(self.attempts(), kept)
        self.setUp()
        self.make_repo()
        self.write_accept('echo "OK [new] greeting"\nexit 1\n')
        result = self.run_runner("partial", "accept-broken")
        self.assertIsNone(result["attempt"])
        self.assertEqual(self.attempts(), "")

    # --- Delivery of an attempt (--accept-only --base attempt/<slug>-<n>) ---

    def deliver_attempt(self, name, expect="finished", reason=None, **env):
        result = self.accept_only_args(("--accept-only", "--base", name), expect, reason, **env)
        self.assertEqual(result["from_attempt"], name)
        return result

    def accept_only_args(self, args, expect, reason, **env):
        # A logged out claude: the delivery must not need the login.
        result = self.run_runner("logged-out", expect, reason, args, **env)
        self.assertEqual(result["mode"], "accept-only")
        self.assertFalse((self.state / "started").exists(), "the agent was started")
        return result

    def make_attempt(self, accept="grep -q hell greeting.txt\n", **conf):
        """A stopped run whose uncommitted work passes the script."""
        self.make_repo(**conf)
        self.write_accept(accept)
        result = self.run_runner("partial", "stopped")
        name = self.assert_attempt(result)
        (self.state / "started").unlink()
        return result, name

    def test_deliver_the_attempt(self):
        for branches, merge in (("trunk", "pr"), ("dev", "local")):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(branches, merge)
                if merge == "local":
                    # The card with a milestone: the closing commit names it.
                    (self.repo / CARD).write_text(
                        CARD_TEXT.replace("priority: 1", "priority: 1\nmilestone: v2")
                    )
                    self.git("add", CARD)
                    self.git("commit", "-q", "-m", "docs: milestone")
                    self.git("push", "-q", "origin", self.target)
                self.owner_hooks('pwd > "$FAKE_STATE/owner-hook"\n')
                self.write_accept("grep -q hell greeting.txt\n")
                first = self.run_runner("partial", "stopped")
                name = self.assert_attempt(first)
                (self.state / "started").unlink()
                attempt = self.git("rev-parse", name)
                tmpdir = self.use_tmpdir()
                result = self.deliver_attempt(name)
                self.assertEqual(list(tmpdir.glob("runner-*")), [])
                self.assertEqual(result["base"], self.target)
                self.assertEqual(result["base_commit"], first["base_commit"])
                self.assertEqual(
                    result["checks"],
                    [
                        {"name": "task", "before": 2, "after": 0, "failed": None},
                        {"name": "project", "before": 0, "after": 0},
                    ],
                )
                # The attempt stays as it is; the task branch closes it.
                self.assertEqual(self.git("rev-parse", name), attempt)
                self.assertEqual(self.git("rev-parse", f"{BRANCH}^"), attempt)
                self.assertTrue(result["commits"][-1].endswith(f"chore: close task {SLUG}"))
                body = self.git("log", "-1", "--format=%B|%an <%ae>", BRANCH)
                trailers = f"Closes-Task: {SLUG}"
                if merge == "local":
                    trailers += "\nMilestone: v2"
                self.assertEqual(
                    body,
                    f"chore: close task {SLUG}\n\n{trailers}\n|Owner <owner@example.com>",
                )
                self.assertNotIn(CARD, self.git("ls-tree", "-r", "--name-only", BRANCH))
                self.assertEqual(
                    Path((self.state / "owner-hook").read_text().strip()),
                    self.result_dir(result) / "close",
                )
                self.assertFalse((self.state / "post-checkout").exists())
                # The sandbox of the run of the attempt goes with the delivery.
                self.assertFalse(Path(first["sandbox"], "work").exists())
                self.assertFalse((self.repo / ACCEPT).exists())
                if merge == "pr":
                    gh = (self.state / "gh").read_text()
                    self.assertIn(f"--base\n{self.target}\n--head\n{BRANCH}", gh)
                    self.assertEqual(
                        self.git("ls-remote", "origin", BRANCH).split()[0],
                        self.git("rev-parse", BRANCH),
                    )
                else:
                    self.assertEqual(self.git("ls-remote", "origin", BRANCH), "")
                    # The attempt changes README.md: the owner's edit would block the merge.
                    self.git("checkout", "--", "README.md")
                    subprocess.run(
                        ["bash", "-c", result["next"]], cwd=self.repo, env=self.env,
                        check=True, capture_output=True,
                    )
                    self.assertEqual(self.git("show", f"{self.target}:greeting.txt"), "hell")
                    self.assertEqual(self.git("branch", "--list", BRANCH), "")

    def test_deliver_the_attempt_takes_the_base_of_its_run(self):
        """main moves on after the attempt: the checks before take the old base."""
        first, name = self.make_attempt()
        (self.repo / "greeting.txt").write_text("hell\n")
        self.git("add", "greeting.txt")
        self.git("commit", "-q", "-m", "main moves on")
        self.git("push", "-q", "origin", "main")
        result = self.deliver_attempt(name)
        self.assertEqual(result["base_commit"], first["base_commit"])
        self.assertEqual(result["checks"][0]["before"], 2)

    def test_deliver_the_attempt_untracked_card(self):
        """The owner's copy of the card the run started with goes with the delivery."""
        self.make_attempt(card="untracked")
        self.assertTrue((self.repo / CARD).exists())
        self.deliver_attempt(f"attempt/{SLUG}-1")
        self.assertFalse((self.repo / CARD).exists())

    def test_deliver_the_attempt_behind_the_integration_branch(self):
        self.make_attempt(merge="local")
        self.git("commit", "-q", "--allow-empty", "-m", "main moves on")
        result = self.deliver_attempt(f"attempt/{SLUG}-1")
        self.assertTrue(any("rebase the task branch" in note for note in result["notes"]))

    def test_deliver_the_attempt_fails_the_checks(self):
        first, name = self.make_attempt()
        attempt = self.git("rev-parse", name)
        self.write_accept(ACCEPT_TEXT)
        result = self.deliver_attempt(name, "check-failed", "task")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.assertNotIn(BRANCH, self.remote_heads())
        self.assertFalse((self.state / "gh").exists())
        self.assertEqual(self.git("rev-parse", name), attempt)
        self.assertIsNone(result["attempt"])
        self.assertTrue(Path(first["sandbox"], "work").is_dir())
        self.assertTrue((self.repo / ACCEPT).exists())
        # The fixed script then delivers the same attempt.
        self.write_accept("grep -q hell greeting.txt\n")
        self.deliver_attempt(name)

    def test_deliver_the_attempt_refusals(self):
        first, name = self.make_attempt()
        attempt = self.git("rev-parse", name)
        self.deliver_attempt(f"attempt/{SLUG}-9", "error", "no run")
        # The owner adds a commit to the attempt.
        moved = self.git("commit-tree", f"{name}^{{tree}}", "-p", name, "-m", "by hand")
        self.git("update-ref", f"refs/heads/{name}", moved)
        self.deliver_attempt(name, "error", "as it was saved")
        self.git("update-ref", f"refs/heads/{name}", attempt)
        # A hook of the owner refuses the closing commit.
        self.owner_hooks("echo refused >&2\nexit 1\n")
        result = self.deliver_attempt(name, "error", "closing commit")
        self.assertIn("refused", (self.result_dir(result) / "close-commit.log").read_text())
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.git("config", "--unset", "core.hooksPath")
        # An older runner did not record the commit of the attempt.
        path = self.result_dir(first) / "result.json"
        old = json.loads(path.read_text())
        del old["attempt"]["commit"]
        path.write_text(json.dumps(old))
        self.deliver_attempt(name, "error", "older runner")
        path.write_text(json.dumps(first))
        self.deliver_attempt(name)
        self.assertEqual(self.git("rev-parse", name), attempt)
        (self.repo / ACCEPT).parent.mkdir(parents=True, exist_ok=True)
        self.write_accept("grep -q hell greeting.txt\n")
        self.deliver_attempt(name, "error", "has delivered")
        # Not an attempt of this task: refused as before, code 2.
        for base in (BASE, f"attempt/{SLUG}-more-1", f"attempt/{SLUG}-0", "attempt/other-1"):
            with self.subTest(base=base):
                process = self.start(args=("--accept-only", "--base", base))
                out, err = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 2, err)
                self.assertEqual(out, "")
                self.assertIn("--accept-only", err)

    def test_deliver_the_attempt_kept_from_acceptance(self):
        """Kept from the acceptance of runner-deliver-attempt: --no-pr, a script
        that proves nothing on the base of the attempt run."""
        _, name = self.make_attempt()
        self.write_accept(
            'if grep -q demo README.md; then echo "OK [new] readme"\n'
            'else echo "FAIL [new] readme"; s=1; fi\nexit ${s:-0}\n'
        )
        self.deliver_attempt(name, "accept-broken")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")
        self.write_accept("grep -q hell greeting.txt\n")
        result = self.accept_only_args(("--accept-only", "--base", name, "--no-pr"),
                                       "finished", None)
        self.assertIsNone(result["pull_request"])
        self.assertFalse((self.state / "gh").exists(), "gh was called")
        pushed = self.git("ls-remote", "origin", f"refs/heads/{BRANCH}").split("\t")[0]
        self.assertEqual(pushed, self.git("rev-parse", BRANCH))

    def test_deliver_a_closed_attempt(self):
        """The agent closed the task: the attempt goes as it is, without a closing commit."""
        for merge in ("pr", "local"):
            with self.subTest(merge=merge):
                self.setUp()
                self.make_repo(merge=merge)
                first = self.run_runner("", "incomplete", FAKE_STEPS="")
                name = self.assert_attempt(first)
                attempt = self.git("rev-parse", name)
                (self.state / "started").unlink()
                result = self.deliver_attempt(name)
                self.assertEqual(self.git("rev-parse", BRANCH), attempt)
                self.assertEqual(self.git("rev-parse", name), attempt)
                self.assertEqual(
                    [line.split(" ", 1)[1] for line in result["commits"]],
                    ["feat: greeting", f"chore: close task {SLUG}"],
                )
                self.assertFalse(Path(first["sandbox"], "work").exists())
                self.assertFalse((self.repo / ACCEPT).exists())
                if merge == "pr":
                    gh = (self.state / "gh").read_text()
                    self.assertIn("--title\nAdd a greeting\n", gh)

    def test_deliver_an_attempt_that_deletes_the_card(self):
        """The commit of the attempt deletes the card: no Closes-Task, not a closed task."""
        self.make_repo()
        first = self.run_runner("partial-rm-card", "stopped")
        name = self.assert_attempt(first)
        self.assertNotIn(CARD, self.git("ls-tree", "-r", "--name-only", name))
        (self.state / "started").unlink()
        self.deliver_attempt(name, "error", f"without the trailer Closes-Task: {SLUG}")
        self.assertEqual(self.git("branch", "--list", BRANCH), "")

    def test_docker_deliver_the_attempt(self):
        """The checks clone a copy without alternates; the commit runs in a container."""
        self.make_repo(extra=DOCKER_CONF)
        self.use_docker()
        self.write_accept(
            "set -e\ngrep -q hell greeting.txt\ngit cat-file -e HEAD^{tree}\n"
            "test ! -e .git/objects/info/alternates\n"
        )
        result = self.run_runner("partial", "stopped")
        name = self.assert_attempt(result)
        (self.state / "started").unlink()
        del self.env["CLAUDE_CODE_OAUTH_TOKEN"]
        self.deliver_attempt(name)
        commits = [a for a in self.containers().values() if "commit" in a]
        self.assertEqual(len(commits), 2)
        self.assert_no_containers()

    # --- Delivery ---

    # --- A task of a batch: push without a pull request ---

    def assert_pushed_without_pr(self, result):
        self.assertTrue(result["no_pr"])
        self.assertIsNone(result["pull_request"])
        self.assertIsNone(result["next"])
        self.assertFalse((self.state / "gh").exists(), "gh was called")
        self.assertEqual(
            self.git("ls-remote", "origin", BRANCH).split()[0], self.git("rev-parse", BRANCH)
        )
        self.assertEqual(result["notes"], [])

    def test_no_pr(self):
        for hosting in ("github", "gitlab"):
            with self.subTest(hosting=hosting):
                self.setUp()
                self.make_repo(hosting=hosting)
                self.git("config", "receive.advertisePushOptions", "true", cwd=self.remote)
                hook = self.remote / "hooks/pre-receive"
                hook.write_text(
                    '#!/bin/sh\nenv | grep ^GIT_PUSH_OPTION_ > "$FAKE_STATE/options" || true\n'
                    "echo https://gitlab.com/owner/repo/-/merge_requests/3 >&2\n"
                )
                hook.chmod(0o755)
                result = self.run_runner(args=("--no-pr",))
                self.assert_pushed_without_pr(result)
                self.assertNotIn("merge_request", (self.state / "options").read_text())
                self.assertEqual(len(result["commits"]), 2)

    def test_no_pr_chain(self):
        """The second task of a batch starts from the pushed branch of the first."""
        self.make_repo()
        base = self.make_base()
        result = self.run_runner(args=("--no-pr", "--base", BASE))
        self.assert_pushed_without_pr(result)
        self.assertEqual(result["base"], BASE)
        self.git("merge-base", "--is-ancestor", base, BRANCH)
        self.assertEqual(self.git("rev-parse", BASE), base)

    def test_no_pr_local_base(self):
        self.make_repo()
        self.make_base(push=False)
        result = self.run_runner(args=("--base", BASE, "--no-pr"))
        note = f"the base {BASE} is not on origin: the pushed branch carries its commits"
        self.assertEqual(result["notes"], [note])
        self.assertIsNone(result["pull_request"])
        self.assertFalse((self.state / "gh").exists(), "gh was called")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", BASE), "")

    def test_no_pr_accept_only(self):
        self.make_repo()
        self.fail_by_the_script(args=("--no-pr",))
        result = self.run_runner("logged-out", args=("--accept-only", "--no-pr"))
        self.assertEqual(result["mode"], "accept-only")
        self.assert_pushed_without_pr(result)

    def test_no_pr_in_local_mode(self):
        """With MERGE_MODE=local nothing is pushed: the key changes nothing."""
        self.make_repo(merge="local")
        result = self.run_runner(args=("--no-pr",))
        self.assertIsNone(result["pull_request"])
        self.assertEqual(self.git("ls-remote", "origin", BRANCH), "")
        self.assertTrue(result["next"].startswith(f"git switch {self.target}"))

    def test_no_pr_refusals(self):
        self.make_repo()
        for args in (("--no-pr", "--no-pr"), ("--no-pr", "--base")):
            with self.subTest(args=args):
                process = self.start(args=args)
                out, err = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 2, err)
                self.assertEqual(out, "")
                self.assertIn("[--no-pr]", err)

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


def load_runner():
    # No __pycache__ next to the script in the repository.
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("runner", ROOT / ".claude/scripts/runner.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def serve(handle):
    """A local TCP server on a free port that runs handle(socket) per connection."""
    handler = type("Handler", (socketserver.BaseRequestHandler,),
                   {"handle": lambda self: handle(self.request)})
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def read_head(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    return data.decode("latin-1")


class ProxyTest(unittest.TestCase):
    """The proxy of the run in this process, with local servers in place of the world."""

    def setUp(self):
        self.runner = load_runner()
        self.seen = []  # heads the origin and the upstream proxy got
        self.logs = []
        self.servers = []

        def echo(sock):
            data = sock.recv(4096)
            self.seen.append(("origin", data.decode("latin-1")))
            if data.startswith(b"GET "):
                sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            else:
                sock.sendall(b"echo:" + data)

        def upstream(sock):
            head = read_head(sock)
            self.seen.append(("upstream", head))
            if f"Proxy-Authorization: Basic {self.login}" not in head:
                sock.sendall(b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n")
                return
            if not head.startswith("CONNECT "):
                sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
                return
            sock.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            sock.sendall(b"echo:" + sock.recv(4096))

        self.login = base64.b64encode(b"owner:p@ss").decode()
        self.origin = self.start(serve(echo))
        self.upstream = self.start(serve(upstream))

    def start(self, server):
        self.servers.append(server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def proxy(self, allow=("localhost",), private=(), https=None, http=None, no_proxy=""):
        parse = self.runner.parse_upstream
        config = self.runner.ProxyConfig(
            allow=tuple(allow), private=tuple(private),
            https=parse(https) if https else None, http=parse(http) if http else None,
            no_proxy=no_proxy, log=self.logs.append,
        )
        server = self.runner.make_proxy(config, port=0, bind="127.0.0.1")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def ask(self, port, request, then=b""):
        """The answer head of the proxy, and the answer to `then` sent through it."""
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            sock.sendall(request.encode())
            head, _, early = read_head(sock).partition("\r\n\r\n")
            body = early.encode("latin-1")
            if then and " 200 " in head.split("\r\n")[0]:
                sock.sendall(then)
                body += sock.recv(4096)
            else:
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    body += chunk
            return head, body

    def connect(self, port, target, then=b"ping"):
        return self.ask(port, f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n", then)

    def test_host_not_in_the_list(self):
        port = self.proxy(allow=("api.anthropic.com", "*.example.org"))
        head, body = self.connect(port, "evil.example:443")
        self.assertIn(" 403 ", head)
        self.assertIn(b"RUNNER_ALLOW_HOSTS", body)
        self.assertEqual(self.logs, ["denied evil.example"])
        self.assertEqual(self.seen, [], "the proxy reached out")

    def test_address_that_is_not_public(self):
        port = self.proxy()
        head, _ = self.connect(port, f"localhost:{self.origin}")
        self.assertIn(" 403 ", head)
        self.assertIn("is not public", self.logs[0])
        self.assertTrue(self.logs[0].startswith("denied localhost:"))

    def test_project_host_may_be_private(self):
        port = self.proxy(private=("localhost",))
        head, body = self.connect(port, f"localhost:{self.origin}")
        self.assertIn(" 200 ", head)
        self.assertEqual(body, b"echo:ping")

    def test_owner_proxy_with_login(self):
        port = self.proxy(allow=("api.anthropic.com",),
                          https=f"owner:p%40ss@127.0.0.1:{self.upstream}")
        head, body = self.connect(port, "api.anthropic.com:443")
        self.assertIn(" 200 ", head)
        self.assertEqual(body, b"echo:ping")
        upstream = [text for who, text in self.seen if who == "upstream"]
        self.assertTrue(upstream[0].startswith("CONNECT api.anthropic.com:443 HTTP/1.1"))

    def test_owner_proxy_refuses(self):
        port = self.proxy(allow=("api.anthropic.com",),
                          https=f"http://owner:wrong@127.0.0.1:{self.upstream}")
        head, _ = self.connect(port, "api.anthropic.com:443")
        self.assertIn(" 502 ", head)
        self.assertEqual(self.logs, ["failed api.anthropic.com: the upstream proxy answered 407"])

    def test_no_proxy_goes_direct(self):
        port = self.proxy(private=("localhost",), no_proxy="example.org, localhost",
                          https=f"http://owner:p%40ss@127.0.0.1:{self.upstream}")
        head, body = self.connect(port, f"localhost:{self.origin}")
        self.assertEqual(body, b"echo:ping")
        self.assertEqual([who for who, _ in self.seen], ["origin"])

    def test_plain_http(self):
        port = self.proxy(private=("localhost",))
        request = (f"GET http://localhost:{self.origin}/a?b=1 HTTP/1.1\r\n"
                   f"Host: localhost:{self.origin}\r\nProxy-Authorization: Basic eA==\r\n"
                   "Connection: keep-alive\r\n\r\n")
        head, body = self.ask(port, request)
        self.assertIn(" 200 ", head)
        self.assertEqual(body, b"ok")
        origin = self.seen[0][1]
        self.assertTrue(origin.startswith("GET /a?b=1 HTTP/1.1\r\n"), origin)
        self.assertNotIn("Proxy-Authorization", origin)
        self.assertIn("Connection: close", origin)
        self.assertNotIn("keep-alive", origin)

    def test_plain_http_one_request(self):
        """A second request on the connection, to a host off the list, goes nowhere."""
        port = self.proxy(allow=("api.anthropic.com",),
                          http=f"http://owner:p%40ss@127.0.0.1:{self.upstream}")
        request = ("POST http://api.anthropic.com/a HTTP/1.1\r\nHost: api.anthropic.com\r\n"
                   "Content-Length: 4\r\n\r\nbody"
                   "GET http://evil.example/ HTTP/1.1\r\nHost: evil.example\r\n\r\n")
        self.ask(port, request)
        upstream = [text for who, text in self.seen if who == "upstream"]
        self.assertEqual(len(upstream), 1)
        self.assertNotIn("evil.example", upstream[0])
        self.assertIn("Proxy-Authorization: Basic", upstream[0])

    def test_chunked_request(self):
        port = self.proxy(private=("localhost",))
        head, _ = self.ask(port, f"POST http://localhost:{self.origin}/ HTTP/1.1\r\n"
                                 "Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n")
        self.assertIn(" 400 ", head)
        self.assertEqual(self.seen, [])

    def test_not_a_proxy_request(self):
        port = self.proxy()
        head, _ = self.ask(port, "GET /local HTTP/1.1\r\nHost: x\r\n\r\n")
        self.assertIn(" 400 ", head)

    def test_host_matches(self):
        match = self.runner.host_matches
        patterns = ("pypi.org", "*.corp.example")
        self.assertTrue(match("PyPI.org.", patterns))
        self.assertTrue(match("git.corp.example", patterns))
        self.assertFalse(match("corp.example", patterns))
        self.assertFalse(match("evilcorp.example", patterns))
        self.assertFalse(match("pypi.org.evil.example", patterns))

    def test_parse_upstream(self):
        parse = self.runner.parse_upstream
        found = parse("squid.corp:3128")
        self.assertEqual((found.host, found.port, found.authorization), ("squid.corp", 3128, None))
        self.assertEqual(parse("http://u:p%40ss@squid.corp").port, 80)
        self.assertEqual(sorted(parse("http://u:p%40ss@squid.corp").secrets), ["p%40ss", "p@ss"])
        for value in ("https://squid.corp:3128", "socks5://squid.corp:1080", "http://:3128"):
            with self.assertRaises(ValueError):
                parse(value)


def run_parallel():
    """The tests wait for processes most of the time, so run them side by side."""
    loader = unittest.defaultTestLoader
    names = [(case, name) for case in (RunnerTest, ProxyTest)
             for name in loader.getTestCaseNames(case)]

    def run_one(item):
        case, name = item
        result = unittest.TestResult()
        case(name).run(result)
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
