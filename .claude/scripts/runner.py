#!/usr/bin/env python3
"""Run one task card with /go in a sandbox and accept the result.

    python3 .claude/scripts/runner.py <slug> [--base <branch>] [--accept-only] [--no-pr]

The runner is a plain program, not an agent. It clones the repository into a
sandbox, runs `claude -p "/go <slug> --runner"` there, checks the result in a fresh
clone and brings the task branch back. With MERGE_MODE=pr it also pushes the branch
and opens a pull request; it never merges. --no-pr pushes the branch without a pull
request: a task of a batch, whose branch the next task takes as --base. With
MERGE_MODE=local nothing is pushed, and --no-pr changes nothing.

The task starts from the integration branch (main or dev), or from the branch named
by --base: the branch of another task or an attempt. In the sandbox the integration
branch points to the commit of the base, and the checks before the run take it.
With MERGE_MODE=pr a base found on origin is also the target of the pull request.

--accept-only starts no agent: it takes the finished task branch from the sandbox of
the last run of the task, runs the checks before on the base of that run and the
checks after on the branch, and delivers the branch as a run of the agent would.
After `check-failed` because of a wrong acceptance script, the fixed script is
checked this way. The sandbox stays until a run delivers the task.

A run of the agent that delivers nothing keeps its work in the local branch
attempt/<slug>-<n>, the next free number: the commits of the sandbox and a commit of
the uncommitted files, ignored files left out. The commit runs the owner's hooks (in a
container with docker), never the settings, hooks or attributes of the sandbox. A
refused commit leaves attempt.diff in the run directory. `attempt` of the result names
the branch, its commit and the diff; `--base attempt/<slug>-<n>` goes on from the
attempt with the agent.

`--accept-only --base attempt/<slug>-<n>` delivers the attempt without the agent: the
checks before run on the base commit of the run that saved it, then the runner commits
`chore: close task <slug>` on the attempt through the owner's hooks, runs the checks
after on that commit and delivers it as the task branch. An attempt where the agent
closed the task gets no closing commit: the checks after run on the attempt itself.
Only the commit the run saved is delivered; the branch of the attempt does not change.

A run of the agent is complete only if run.jsonl shows a call of the Skill tool whose
input `skill` is each name of STEPS: polish and code-review. When the checks after
pass and a step has no call, the status is incomplete: `reason` names the missing
steps, nothing is delivered, the work is kept as an attempt and the sandbox stays.
--accept-only does not look for the steps.

KEPT_CHECKS in .claude/workflow.conf of the base commit lists the kept checks: paths
relative to the repository, files or folders, separated by spaces; empty – no
protection. If the task branch changes, deletes or renames a file of the base under
KEPT_CHECKS, the status is kept-check-changed before the checks after: `reason` names
the files, nothing is delivered, the work of the agent is kept as an attempt. New files
there are allowed. The rule holds for --accept-only too. `changed_tests` of every
result lists the test files of the base the branch deleted ("deleted") or where it
removed or changed a line with `assert` or `expect` ("assertions"). A test file is
test_*.py, *_test.py, *_test.go, *.test.<ext>, *.spec.<ext> or any file in a folder
tests/, test/ or __tests__/.

Settings in .claude/workflow.conf: RUNNER_CHECK (project check, a shell command),
RUNNER_TIMEOUT (minutes, for the agent and for each check), RUNNER_ISOLATION (none or
docker) and RUNNER_IMAGE (the image for docker; empty – the image the runner builds
from .claude/runner/Dockerfile). An optional <TASKS_DIR>/<slug>.accept.sh checks one
task; it must fail before the run.

The script runs only with its mark <TASKS_DIR>/<slug>.accept.ok, written by
`workflow.sh accept-ok <slug>` after the second opinion: the first word of the mark is
the SHA-256 of the script. No mark or another hash – status accept-unreviewed, no
agent. After `finished` the runner removes the mark with the script.

A check line of the script output (stdout or stderr) reads `OK [new] <text>` or
`FAIL [keep] <text>`: [new] must appear – it fails before the run and passes after;
[keep] must stay – it passes before and after. A script that prints check lines must,
before the run, fail some [new] line, fail no [keep] line and exit non-zero, otherwise
the status is accept-broken and the agent does not start. After the run it passes
only with exit code 0 and no FAIL line. `failed` of the task check in the result
lists the texts of the failed lines by stage. A script without check lines is judged
by its exit code alone.

With RUNNER_ISOLATION=docker the agent and every check run in containers that see only
the clones of the run. RUNNER_NETWORK=open puts them in the Docker network NETWORK;
allowlist (the default) puts them in an internal network of the run, where the proxy
of the run (`runner.py --proxy`) lets only DEFAULT_ALLOW_HOSTS and RUNNER_ALLOW_HOSTS
through, by way of the owner's HTTPS_PROXY if it is set. The agent logs in with
CLAUDE_CODE_OAUTH_TOKEN (`claude setup-token`) from the environment or from
TOKEN_FILE.

`tokens` of the result counts the tokens of the agent with its subagents: `input`,
`cache_write`, `cache_read` and `output`. `source` "result": the sum of `modelUsage`
over the models in the last result event that has it; work after that event is not
counted. "log": no such event, the sum of `message.usage` over the messages of
run.jsonl; `output` is then less than the real one, the log shows only the start of an
answer. null – no agent worked.

Progress goes to stderr. The result is JSON on stdout and in result.json of the run
directory. Exit code 0 means status "finished".
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import ipaddress
import json
import os
import posixpath
import re
import shutil
import signal
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from contextlib import contextmanager
from urllib.parse import unquote, urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
CONF = ".claude/workflow.conf"
NO_OBJECT = "0" * 40
NETWORK_TIMEOUT = 120
# The first git with GIT_ATTR_SOURCE: it keeps the attributes of the agent's tree
# away from the host. An older git gives a warning with docker, not a refusal.
MIN_GIT = (2, 41)
STOP_GRACE = 10
POLL = 0.5
# {`source` of `tokens`: {field: its key in the log}}: `modelUsage` and `message.usage`.
TOKEN_KEYS = {
    "result": {
        "input": "inputTokens",
        "cache_write": "cacheCreationInputTokens",
        "cache_read": "cacheReadInputTokens",
        "output": "outputTokens",
    },
    "log": {
        "input": "input_tokens",
        "cache_write": "cache_creation_input_tokens",
        "cache_read": "cache_read_input_tokens",
        "output": "output_tokens",
    },
}
# SIGHUP: a closed terminal must not leave the agent running.
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)

CONF_DEFAULTS = {
    "PROFILE": "project",
    "BRANCH_MODEL": "trunk",
    "MERGE_MODE": "local",
    "HOSTING": "",
    "CODE_DIR": ".",
    "TASKS_DIR": ".context/tasks",
    "RUNNER_CHECK": "",
    "RUNNER_TIMEOUT": "45",
    "RUNNER_ISOLATION": "none",
    "RUNNER_IMAGE": "",
    "RUNNER_NETWORK": "allowlist",
    "RUNNER_ALLOW_HOSTS": "",
    "KEPT_CHECKS": "",
}
# Variables that move the run away from the owner's subscription login.
FOREIGN_AUTH = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)
TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"
TOKEN_FILE = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "workflow-runner"
    / "claude-token"
)
ISOLATIONS = ("none", "docker")
CONTAINER_HOME = "/home/runner"
# `docker run` gives this code when Docker itself fails: no image, a bad mount.
DOCKER_FAILED = 125
# The build context of the default image, taken from the base commit. A project adds
# its packages to the Dockerfile there or sets its own image with RUNNER_IMAGE.
RUNNER_DIR = ".claude/runner"
# An older default image is rebuilt from scratch: claude in it does not update itself.
IMAGE_MAX_DAYS = 7
# Containers of the runner do not share a network with other containers of the server.
NETWORK = "workflow-runner"
# RUNNER_NETWORK: open – the network NETWORK, any address; allowlist – a network of the
# run without a way out, except the proxy of the run.
NETWORKS = ("open", "allowlist")
# The proxy lets these hosts through; RUNNER_ALLOW_HOSTS of the project adds to them.
DEFAULT_ALLOW_HOSTS = (
    "api.anthropic.com",
    "pypi.org",
    "files.pythonhosted.org",
    "registry.npmjs.org",
)
# A host name, or "*." and a domain for its subdomains.
HOST_PATTERN = r"(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*"
PROXY_PORT = 3128
# The first Docker whose internal networks do not resolve outside names.
DOCKER_MIN = 26
PROXY_START = 30
# The variables of the owner's own proxy, for example a corporate squid: the proxy of
# the run and the image build go through it; the agent never gets it.
OWNER_PROXY = {
    "RUNNER_UPSTREAM_HTTPS": ("HTTPS_PROXY", "https_proxy"),
    "RUNNER_UPSTREAM_HTTP": ("HTTP_PROXY", "http_proxy"),
    "RUNNER_UPSTREAM_NO_PROXY": ("NO_PROXY", "no_proxy"),
}
BUILD_PROXY = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")
# Set by a calling git hook, they would point git at the wrong repository.
GIT_LOCAL = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_PREFIX",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
)


# The task branch of the sandbox in the inspection repository of the runner.
INSPECTED = "refs/inspected/tip"

# A branch name the runner accepts for --base: no option, no ref path, no commit.
BRANCH_PATTERN = r"[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*"
COMMIT_PATTERN = r"[0-9a-f]{7,40}"
# The steps of /go the agent must call with the Skill tool: no call – status incomplete.
STEPS = ("polish", "code-review")
# A check line of the acceptance script: the result, the marker, the text.
MARK_LINE = re.compile(r"(OK|FAIL) \[(new|keep)\] (.*)")
# A test file by its name, or by a folder of its path; see find_changed_tests().
TEST_NAME = re.compile(r"test_.*\.py|.*_test\.py|.*_test\.go|.+\.(test|spec)\.[^./]+")
TEST_FOLDERS = ("tests", "test", "__tests__")
# A removed or changed line with one of these words changes what a test checks.
ASSERT_WORDS = ("assert", "expect")


class RunError(Exception):
    """The run cannot go on: the reason and the status for the result."""

    def __init__(self, reason, status="error"):
        super().__init__(reason)
        self.status = status


class Interrupted(BaseException):
    """One of STOP_SIGNALS. Not an Exception: no handler may swallow it."""


def log(text):
    print(f"runner: {text}", file=sys.stderr, flush=True)


# --- Processes -----------------------------------------------------------------


def clean_env(keep_token=False):
    """The environment without traces of the calling Claude session and git hook."""
    env = {}
    for key, value in os.environ.items():
        if key == TOKEN:
            keep = keep_token
        else:
            keep = not key.startswith(("CLAUDECODE", "CLAUDE_CODE_")) and key not in GIT_LOCAL
        if keep:
            env[key] = value
    return env


def process_table():
    """{pid: (parent pid, start time)}"""
    out = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,lstart="],
        env={**os.environ, "LC_ALL": "C"},
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    table = {}
    for line in out.splitlines():
        pid, ppid, started = line.split(None, 2)
        table[int(pid)] = (int(ppid), started)
    return table


class ProcessTree:
    """A process and every descendant seen so far.

    Commands of the agent run in sessions of their own, so a signal to the process
    group does not reach them. Descendants are remembered while their parents live.
    """

    def __init__(self, process):
        self.process = process
        self.seen = {}

    def refresh(self):
        table = process_table()
        # A remembered process may have lost its parent but still have children.
        known = {self.process.pid} if self.process.poll() is None else set()
        known |= self.living(table)
        grown = True
        while grown:
            found = {pid for pid, (ppid, _) in table.items() if ppid in known} - known
            known |= found
            grown = bool(found)
        self.seen.update({pid: table[pid][1] for pid in known if pid in table})

    def living(self, table):
        """Remembered processes that still run; a reused pid has another start time."""
        return {pid for pid, start in self.seen.items() if table.get(pid, (0, ""))[1] == start}

    def stop(self):
        try:
            self.stop_all()
        except Interrupted:
            # Later signals are ignored, so the second pass reaches the end.
            self.stop_all()
            raise

    def stop_all(self):
        self.refresh()
        if self.process.poll() is None:
            self.process.terminate()
            deadline = time.monotonic() + STOP_GRACE
            while self.process.poll() is None and time.monotonic() < deadline:
                self.refresh()
                time.sleep(0.1)
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
        for sign in (signal.SIGTERM, signal.SIGKILL):
            for pid in self.living(process_table()):
                try:
                    os.kill(pid, sign)
                except ProcessLookupError:
                    pass
            deadline = time.monotonic() + 2
            while self.living(process_table()) and time.monotonic() < deadline:
                time.sleep(0.1)


class Done(NamedTuple):
    code: int | None  # None on timeout
    out: str
    err: str


def remove_container(name):
    """Stopping `docker run` does not stop its container: remove it by name."""
    if not name:
        return
    # A stop signal must not break the removal; it comes right after it.
    blocked = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    try:
        run(["docker", "rm", "-f", name], ROOT, NETWORK_TIMEOUT)
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, blocked)


def run(command, cwd, timeout, env=None, container=None, stdin=subprocess.DEVNULL):
    """Run a command; `container` is the name of the container it starts, if any."""
    # Files, not pipes: a child left behind cannot block the read.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=clean_env() if env is None else env,
            stdin=stdin,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            ProcessTree(process).stop()
            code = None
        except BaseException:
            ProcessTree(process).stop()
            raise
        finally:
            remove_container(container)
        texts = []
        for stream in (out, err):
            stream.seek(0)
            texts.append(stream.read().decode("utf-8", "replace"))
        return Done(code, *texts)


def git_env(extra=None):
    env = clean_env()
    configured = run(["git", "config", "core.sshCommand"], ROOT, NETWORK_TIMEOUT).out.strip()
    ssh = env.get("GIT_SSH_COMMAND") or configured or "ssh"
    env.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_SSH_COMMAND=f"{ssh} -o BatchMode=yes",
        GH_PROMPT_DISABLED="1",
        # The commits as they are: the agent can write refs/replace in the sandbox.
        GIT_NO_REPLACE_OBJECTS="1",
        # No fetch of a missing object with the remote settings of a clone (git 2.45+).
        GIT_NO_LAZY_FETCH="1",
    )
    env.update(extra or {})
    return env


def git_try(*args, cwd=ROOT, timeout=NETWORK_TIMEOUT, env=None, stdin=subprocess.DEVNULL):
    return run(["git", *args], cwd, timeout, git_env(env), stdin=stdin)


def git(*args, cwd=ROOT, timeout=NETWORK_TIMEOUT, env=None):
    done = git_try(*args, cwd=cwd, timeout=timeout, env=env)
    if done.code is None:
        raise RunError(f"git {args[0]} did not answer in {timeout:g} s")
    if done.code != 0:
        raise RunError(f"git {args[0]} failed: {done.err.strip()[-500:]}")
    return done.out.strip()


def git_version(text):
    """(major, minor) of the output of `git version`, or None."""
    found = re.match(r"git version (\d+)\.(\d+)", text.strip())
    return (int(found[1]), int(found[2])) if found else None


def git_warning():
    """A warning when the git of the host may not know GIT_ATTR_SOURCE, or None.

    With docker the host git checks out the branch of the agent: an older git takes
    the attributes of that branch, and they pick filters of the owner's git config.
    """
    done = run(["git", "version"], ROOT, NETWORK_TIMEOUT)
    text = done.out.strip() if done.code == 0 else ""
    version = git_version(text)
    if version is not None and version >= MIN_GIT:
        return None
    minimum = f"{MIN_GIT[0]}.{MIN_GIT[1]}"
    found = f"{text[:200]!r}" if version is not None else "of an unknown version"
    return (
        f"git {found} is older than {minimum} or unreadable: the attributes of the "
        f"branch of the agent may run filters of your git config on this machine; "
        f"update git to {minimum} or newer"
    )


def rev(ref, cwd=ROOT):
    """The commit of a ref, or None."""
    done = git_try("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", cwd=cwd)
    return done.out.strip() if done.code == 0 else None


def blob(commit, path, cwd=ROOT):
    """The bytes of a file in a commit, or None."""
    # cat-file, not show: the bytes as committed, never a tree listing.
    shown = subprocess.run(
        ["git", "cat-file", "blob", f"{commit}:{path}"],
        cwd=cwd,
        env={**clean_env(), "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    return shown.stdout if shown.returncode == 0 else None


# --- Settings and the card -----------------------------------------------------


def read_conf(text):
    """workflow.conf is shell syntax, so bash reads it."""
    script = "".join(f"unset {key}\n" for key in CONF_DEFAULTS)
    script += 'eval "$(cat)"\n'
    script += "".join(f'printf "%s\\0" "${{{key}-{chr(1)}}}"\n' for key in CONF_DEFAULTS)
    done = subprocess.run(
        ["bash", "-c", script],
        input=text,
        env=clean_env(),
        capture_output=True,
        check=False,
    )
    values = done.stdout.decode().split("\0")[:-1]
    if done.returncode != 0 or len(values) != len(CONF_DEFAULTS):
        raise RunError(f"cannot read {CONF}: {done.stderr.decode().strip()}")
    return {
        key: default if value == chr(1) else value
        for (key, default), value in zip(CONF_DEFAULTS.items(), values)
    }


def is_stale(created):
    """Whether an image made at `created` (RFC 3339, as Docker gives it) is too old.

    An unreadable time counts as fresh: a rebuild on every run is worse.
    """
    found = re.fullmatch(
        r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)", created
    )
    if not found:
        return False
    zone = "+00:00" if found.group(2) == "Z" else found.group(2)
    made = datetime.fromisoformat(found.group(1) + zone)
    return datetime.now(timezone.utc) - made > timedelta(days=IMAGE_MAX_DAYS)


def inspect_image(name):
    """(id, creation time) of an image, or None."""
    command = ["docker", "image", "inspect", "--format", "{{.Id}} {{.Created}}", name]
    fields = run(command, ROOT, NETWORK_TIMEOUT).out.split()
    return (fields[0], fields[1] if len(fields) > 1 else "") if fields else None


def read_marks(text):
    """The texts of failed check lines by marker; None when there is no check line."""
    marks = None
    for line in text.splitlines():
        found = MARK_LINE.fullmatch(line)
        if not found:
            continue
        marks = marks or {"new": [], "keep": []}
        if found[1] == "FAIL":
            marks[found[2]].append(found[3].strip())
    return marks


def card_fields(content):
    fields = {}
    lines = content.decode("utf-8", "replace").splitlines()
    if lines and lines[0] == "---":
        for line in lines[1:]:
            if line == "---":
                break
            key, separator, value = line.partition(":")
            if separator:
                fields[key.strip()] = value.strip().strip('"')
    return fields


# --- The proxy of the run ------------------------------------------------------
#
# `runner.py --proxy` runs in a container of its own, in the network of the run and in
# NETWORK. The agent and the checks reach the outside only through it.


class Upstream(NamedTuple):
    """The owner's proxy: where to connect and the header that logs in."""

    host: str
    port: int
    authorization: str | None
    secrets: tuple  # the password as given and decoded: either may show up in a text


def parse_upstream(url):
    """The proxy of a HTTPS_PROXY-like value; ValueError names the problem, not the value."""
    if "://" not in url:
        url = f"http://{url}"
    parts = urlsplit(url)
    if parts.scheme != "http":
        raise ValueError(f"the scheme {parts.scheme} is not supported, use http://")
    try:
        port = parts.port or 80
    except ValueError:
        raise ValueError("the port is not a number") from None
    if not parts.hostname:
        raise ValueError("no host")
    authorization = None
    if parts.username is not None:
        password = unquote(parts.password or "")
        login = f"{unquote(parts.username)}:{password}".encode()
        authorization = "Basic " + base64.b64encode(login).decode()
    secrets = tuple({parts.password, unquote(parts.password)} - {""}) if parts.password else ()
    return Upstream(parts.hostname, port, authorization, secrets)


def host_matches(host, patterns):
    host = host.lower().rstrip(".")
    for pattern in patterns:
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]):
                return True
        elif host == pattern:
            return True
    return False


def bypasses(host, no_proxy):
    """Whether NO_PROXY sends the host past the owner's proxy."""
    host = host.lower().rstrip(".")
    for entry in re.split(r"[,\s]+", no_proxy.lower()):
        if entry == "*":
            return True
        entry = entry.lstrip("*").lstrip(".")
        if entry and (host == entry or host.endswith("." + entry)):
            return True
    return False


class ProxyRefusal(Exception):
    """An answer to the client: the HTTP status and the text."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = status


def read_head(sock):
    """The bytes up to the end of the HTTP head, and the bytes after it."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(65536)
        if not chunk:
            raise ProxyRefusal(400, "the request ended early")
        data += chunk
        if len(data) > 65536:
            raise ProxyRefusal(400, "the request head is too long")
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.decode("latin-1"), rest


def request_body_length(headers):
    """The length of the body of a plain HTTP request, from its headers."""
    length = 0
    for line in headers:
        name, _, value = line.partition(":")
        name = name.strip().lower()
        if name == "transfer-encoding":
            raise ProxyRefusal(400, "a chunked request through the proxy is not supported")
        if name == "content-length":
            try:
                length = int(value.strip())
            except ValueError:
                raise ProxyRefusal(400, "Content-Length is not a number") from None
    return length


def send_body(client, server, rest, length):
    """Send `length` bytes of the body, `rest` first; drop whatever follows."""
    data = rest[:length]
    server.sendall(data)
    left = length - len(data)
    while left > 0:
        chunk = client.recv(min(left, 65536))
        if not chunk:
            break
        server.sendall(chunk)
        left -= len(chunk)


def pipe(source, target):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            target.sendall(data)
    except OSError:
        pass
    finally:
        try:
            target.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class ProxyConfig(NamedTuple):
    allow: tuple  # hosts and "*." patterns
    private: tuple  # hosts that may have an address that is not public
    https: Upstream | None
    http: Upstream | None
    no_proxy: str
    log: object  # a function that takes a line


class ProxyHandler(socketserver.BaseRequestHandler):
    config: ProxyConfig

    def handle(self):
        client = self.request
        try:
            head, rest = read_head(client)
            lines = head.split("\r\n")
            method, target, version = (lines[0].split(" ") + ["", ""])[:3]
            if method == "CONNECT":
                host, _, port = target.rpartition(":")
                host = host.strip("[]")
                tunnel = True
            else:
                url = urlsplit(target)
                if url.scheme != "http" or not url.hostname:
                    raise ProxyRefusal(400, f"not a proxy request: {target[:100]}")
                host, port = url.hostname, url.port or 80
                tunnel = False
                body = request_body_length(lines[1:])
            try:
                port = int(port)
            except ValueError:
                raise ProxyRefusal(400, f"no port in {target[:100]}") from None
            server = self.open(host, port, tunnel, method, target, version, lines[1:])
        except ProxyRefusal as refusal:
            reason = {400: "Bad Request", 403: "Forbidden", 502: "Bad Gateway"}[refusal.status]
            text = f"runner proxy: {refusal}\n".encode()
            answer = (
                f"HTTP/1.1 {refusal.status} {reason}\r\nContent-Type: text/plain\r\n"
                f"Content-Length: {len(text)}\r\nConnection: close\r\n\r\n"
            )
            try:
                client.sendall(answer.encode() + text)
            except OSError:
                pass
            return
        except OSError:
            return
        # A long answer may pause: no limit once the connection is made.
        server.settimeout(None)
        with server:
            if not tunnel:
                # One request and its body only: a next request on the same connection
                # could name another host and pass the list.
                send_body(client, server, rest, body)
                pipe(server, client)
                return
            if rest:
                server.sendall(rest)
            other = threading.Thread(target=pipe, args=(client, server), daemon=True)
            other.start()
            pipe(server, client)
            other.join()

    def open(self, host, port, tunnel, method, target, version, headers):
        """The connection to the host or to the owner's proxy, ready for the bytes."""
        config = self.config
        if not host_matches(host, config.allow):
            config.log(f"denied {host}")
            raise ProxyRefusal(403, f"{host} is not allowed: add it to RUNNER_ALLOW_HOSTS")
        upstream = config.https if tunnel else config.http
        if upstream and bypasses(host, config.no_proxy):
            upstream = None
        # The proxy's own header, and a request at a time: the next one may go elsewhere.
        kept = [
            line
            for line in headers
            if line.split(":")[0].strip().lower()
            not in ("proxy-authorization", "proxy-connection", "connection", "keep-alive")
        ]
        if upstream:
            server = self.connect(host, [(upstream.host, upstream.port)])
            login = [f"Proxy-Authorization: {upstream.authorization}"] if upstream.authorization else []
            if tunnel:
                ask = [f"CONNECT {host}:{port} HTTP/1.1", f"Host: {host}:{port}", *login]
                server.sendall(("\r\n".join(ask) + "\r\n\r\n").encode())
                answer, early = read_head(server)
                status = (answer.split(" ") + [""])[1]
                if status != "200":
                    server.close()
                    config.log(f"failed {host}: the upstream proxy answered {status}")
                    raise ProxyRefusal(502, f"the upstream proxy answered {status} for {host}")
                self.request.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n" + early)
                return server
            request = [f"{method} {target} {version}", *kept, *login, "Connection: close"]
        else:
            server = self.connect(host, self.addresses(host, port))
            if tunnel:
                self.request.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                return server
            url = urlsplit(target)
            path = (url.path or "/") + (f"?{url.query}" if url.query else "")
            request = [f"{method} {path} {version}", *kept, "Connection: close"]
        server.sendall(("\r\n".join(request) + "\r\n\r\n").encode("latin-1"))
        return server

    def addresses(self, host, port):
        """Public addresses of the host: others are containers and services of the server.

        The connection goes to a checked address, not to the name: a second lookup
        could give another one.
        """
        try:
            found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as error:
            self.config.log(f"failed {host}: {error}")
            raise ProxyRefusal(502, f"cannot resolve {host}") from None
        private = host_matches(host, self.config.private)
        public = [
            sockaddr[:2]
            for *_, sockaddr in found
            if private or ipaddress.ip_address(sockaddr[0]).is_global
        ]
        if not public:
            self.config.log(f"denied {host}: the address {found[0][4][0]} is not public")
            raise ProxyRefusal(403, f"{host} has no public address")
        return public

    def connect(self, host, addresses):
        error = None
        for address in addresses:
            try:
                return socket.create_connection(address, timeout=NETWORK_TIMEOUT)
            except OSError as failure:
                error = failure
        self.config.log(f"failed {host}: {error}")
        raise ProxyRefusal(502, f"cannot connect to {host}")


class ProxyServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_proxy(config, port=PROXY_PORT, bind="0.0.0.0"):
    handler = type("Handler", (ProxyHandler,), {"config": config})
    return ProxyServer((bind, port), handler)


def proxy_main():
    """The entry of the proxy container: settings come in RUNNER_PROXY_* variables."""

    def say(text):
        print(f"runner proxy: {text}", file=sys.stderr, flush=True)

    def upstream(name):
        value = os.environ.get(name)
        return parse_upstream(value) if value else None

    config = ProxyConfig(
        allow=tuple(os.environ.get("RUNNER_PROXY_ALLOW", "").split()),
        private=tuple(os.environ.get("RUNNER_PROXY_PRIVATE", "").split()),
        https=upstream("RUNNER_UPSTREAM_HTTPS"),
        http=upstream("RUNNER_UPSTREAM_HTTP"),
        no_proxy=os.environ.get("RUNNER_UPSTREAM_NO_PROXY", ""),
        log=say,
    )
    server = make_proxy(config)
    say(f"listening on {PROXY_PORT}")
    server.serve_forever()


class Runner:
    def __init__(self, slug, base=None, accept_only=False, no_pr=False):
        self.slug = slug
        self.branch = f"feature/{slug}"
        # The branch the task starts from; None – the integration branch.
        self.base_name = base
        # No agent: the checks of the finished branch of a kept sandbox.
        self.accept_only = accept_only
        # --accept-only --base attempt/<slug>-<n>: no agent, the delivery of an attempt.
        self.attempt_name = base if accept_only else None
        # MERGE_MODE=pr: push the task branch, open no pull request.
        self.no_pr = no_pr
        self.started = time.monotonic()
        self.agent_stopped = False
        # The STEPS the agent called, see note_steps().
        self.steps = set()
        self.check_logs = []
        # The acceptance script, read by load_checks().
        self.accept = None
        # read_marks() of the task check by stage; a stage not run has no key.
        self.marks = {}
        self.token = None
        self.image = None
        self.image_name = None
        self.containers = 0
        self.proxy = None
        self.run_network = None
        # Values of the run that no kept text may show: the token.
        self.secrets = []
        # Passwords of the owner's proxy: only the proxy of the run gets them, so only
        # proxy.log may show them. A short one would garble every other text.
        self.proxy_secrets = []
        self.owner_proxy = {}
        self.result = {
            "status": "error",
            "task": slug,
            "mode": "accept-only" if accept_only else "agent",
            "base": base,
            "no_pr": no_pr,
            # The base commit as the runner saw it: --accept-only trusts only this.
            "base_commit": None,
            "branch": None,
            "commits": [],
            "pull_request": None,
            "checks": [],
            "seconds": 0,
            "cost_usd": None,
            # The tokens of the agent, see count_tokens().
            "tokens": None,
            "rate_limit": None,
            "permission_denials": [],
            "report": None,
            "log": None,
            "sandbox": None,
            "reason": None,
            "notes": [],
            "next": None,
            # The work of an agent run that delivered nothing, see save_attempt().
            "attempt": None,
            # --accept-only --base: the attempt the run delivers.
            "from_attempt": self.attempt_name,
            # Test files of the base the branch deleted or whose assertions it changed.
            "changed_tests": [],
        }
        cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        # Two projects may share a directory name.
        project = f"{ROOT.name}-{hashlib.sha256(str(ROOT).encode()).hexdigest()[:8]}"
        self.project_dir = cache / "workflow-runner" / project
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.run_dir = self.project_dir / f"{slug}-{stamp}-{os.getpid()}"
        self.run_dir.mkdir(parents=True, mode=0o700)
        self.origin = self.run_dir / "origin.git"
        self.work = self.run_dir / "work"
        self.log_file = self.run_dir / "run.jsonl"
        # The repository that reads the commits of the sandbox, see inspection().
        self.inspect_dir = None
        # The copy of the attempt the checks clone, see copy_attempt().
        self.copy_dir = None
        # The sandbox of the run that saved the attempt, see load_attempt().
        self.attempt_sandbox = None
        # The attempt has no card: the agent closed the task, see load_attempt_card().
        self.attempt_closed = False
        # The commit the task branch of the sandbox starts at, and the owner's git
        # identity there: set by prepare_sandbox().
        self.start = None
        self.identity = {}

    # --- Before the run ---

    def lock(self):
        self.lock_file = open(self.project_dir / f"{self.slug}.lock", "w")
        try:
            fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RunError(f"another runner already works on {self.slug}") from None

    def prepare_isolation(self):
        """The tools, the token and, for docker, the image."""
        agent = not self.accept_only
        # Without ps the runner could not stop the agent or a check.
        tools = ["ps"]
        if self.isolation == "docker":
            tools.append("docker")
        elif agent:
            tools.append("claude")
        for tool in tools:
            if not shutil.which(tool):
                raise RunError(f"{tool} is not installed")
        if self.isolation == "none" and agent:
            for name in FOREIGN_AUTH:
                if os.environ.get(name):
                    raise RunError(f"{name} is set: the run would not use the subscription")
            self.token = os.environ.get(TOKEN) or None
        else:
            # Without the agent only to find it in the commits and to hide it.
            self.token = os.environ.get(TOKEN) or self.read_token()
        self.secrets += [self.token] if self.token else []
        if self.isolation == "none":
            return
        # Only the token goes into a container, not the rest of this environment.
        done = run(["docker", "version", "--format", "{{.Server.Version}}"], ROOT, NETWORK_TIMEOUT)
        if done.code != 0:
            answer = "no answer" if done.code is None else done.err.strip()[-300:]
            raise RunError(f"docker is not available: {answer}")
        major = re.match(r"(\d+)\.", done.out.strip())
        # An older Docker forwards DNS queries of an internal network to the outside:
        # a way out past the proxy.
        if self.allowlist and major and int(major.group(1)) < DOCKER_MIN:
            raise RunError(
                f"RUNNER_NETWORK=allowlist needs Docker {DOCKER_MIN} or newer,"
                f" the server has {done.out.strip()}"
            )
        if agent and not self.token:
            raise RunError(
                f"no {TOKEN}: run `claude setup-token`, then set the variable"
                f" or write the token to {TOKEN_FILE}"
            )
        self.read_owner_proxy()
        self.prepare_network()
        self.prepare_image()
        if self.allowlist:
            self.start_proxy()

    def check_login(self):
        command, env, name = self.contained(["claude", "auth", "status"], "/", agent=True)
        status = run(command, ROOT, NETWORK_TIMEOUT, env, name)
        if name and status.code == DOCKER_FAILED:
            raise RunError(f"docker cannot run {self.image_name}: {status.err.strip()[-300:]}")
        if name and status.code in (126, 127):
            raise RunError(f"the image {self.image_name} has no claude")
        try:
            logged_in = json.loads(status.out).get("loggedIn")
        except ValueError:
            logged_in = False
        if not logged_in:
            how = "check the token" if name else "run `claude auth login`"
            raise RunError(f"claude is not logged in: {how}")

    def read_owner_proxy(self):
        """{variable of the proxy container: value} of the owner's proxy, checked."""
        self.owner_proxy = {}
        # Only the proxy of the run uses it: with open the value is not checked.
        if not self.allowlist:
            return
        for name, sources in OWNER_PROXY.items():
            value = next((os.environ[key] for key in sources if os.environ.get(key)), None)
            if not value:
                continue
            self.owner_proxy[name] = value
            if name == "RUNNER_UPSTREAM_NO_PROXY":
                continue
            try:
                upstream = parse_upstream(value)
            except ValueError as error:
                raise RunError(f"{sources[0]}: {error}") from None
            self.proxy_secrets += upstream.secrets
            if is_loopback(upstream.host):
                raise RunError(f"{sources[0]} points to this machine: a container cannot reach it")

    @staticmethod
    def read_token():
        try:
            return TOKEN_FILE.read_text().strip() or None
        except FileNotFoundError:
            return None
        except OSError as error:
            raise RunError(f"cannot read {TOKEN_FILE}: {error}") from None

    def prepare_network(self):
        """The network NETWORK, created if missing."""
        inspect = ["docker", "network", "inspect", NETWORK]
        if run(inspect, ROOT, NETWORK_TIMEOUT).code == 0:
            return
        command = ["docker", "network", "create", "--label", "workflow-runner", NETWORK]
        created = run(command, ROOT, NETWORK_TIMEOUT)
        # A parallel run may have created it first.
        if created.code != 0 and run(inspect, ROOT, NETWORK_TIMEOUT).code != 0:
            answer = "no answer" if created.code is None else created.err.strip()[-300:]
            raise RunError(f"docker cannot create the network {NETWORK}: {answer}")

    def start_proxy(self):
        """The network of the run without a way out, and the proxy, the only way out."""
        name = f"workflow-runner-{self.run_dir.name}"
        label = f"workflow-runner={self.run_dir.name}"
        command = ["docker", "network", "create", "--internal", "--label", label, name]
        # Remembered first: a stop signal during the create must not leave it behind.
        self.run_network = name
        created = run(command, ROOT, NETWORK_TIMEOUT)
        if created.code != 0:
            answer = "no answer" if created.code is None else created.err.strip()[-300:]
            raise RunError(f"docker cannot create the network {name}: {answer}")
        # The proxy runs this file; a copy, so that an edit during the run does not count.
        folder = self.run_dir / "proxy"
        if ":" in str(folder):
            raise RunError(f"docker cannot mount a path with a colon: {folder}")
        folder.mkdir()
        shutil.copy(Path(__file__), folder / "runner.py")
        hosts = sorted(set(DEFAULT_ALLOW_HOSTS) | set(self.allow_hosts))
        env = clean_env()
        env.update(self.owner_proxy)
        self.proxy = f"{name}-proxy"
        docker = [
            "docker", "run", "-d", "--init",
            "--name", self.proxy, "--label", label,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--network", NETWORK,
            "-v", f"{folder}:{folder}:ro",
            "-e", f"RUNNER_PROXY_ALLOW={' '.join(hosts)}",
            "-e", f"RUNNER_PROXY_PRIVATE={' '.join(self.allow_hosts)}",
        ]  # fmt: skip
        # By name: the password of the owner's proxy is not in the arguments.
        for key in self.owner_proxy:
            docker += ["-e", key]
        docker += [self.image, "python3", str(folder / "runner.py"), "--proxy"]
        started = run(docker, ROOT, NETWORK_TIMEOUT, env)
        if started.code != 0:
            answer = "no answer" if started.code is None else started.err.strip()[-300:]
            raise RunError(f"docker cannot start the proxy: {answer}")
        command = ["docker", "network", "connect", name, self.proxy]
        connected = run(command, ROOT, NETWORK_TIMEOUT)
        if connected.code != 0:
            answer = "no answer" if connected.code is None else connected.err.strip()[-300:]
            raise RunError(f"docker cannot connect the proxy to {name}: {answer}")
        deadline = time.monotonic() + PROXY_START
        while "runner proxy: listening" not in self.proxy_log():
            if time.monotonic() > deadline:
                raise RunError(f"the proxy did not start in {PROXY_START} s: see proxy.log")
            time.sleep(POLL)
        log(f"proxy {self.proxy}, allowed: {' '.join(hosts)}")

    def proxy_log(self):
        done = run(["docker", "logs", self.proxy], ROOT, NETWORK_TIMEOUT)
        return done.out + done.err

    def stop_proxy(self):
        """Remove the proxy and the network of the run; name the refused hosts."""
        if self.proxy:
            text = self.mask(self.proxy_log())
            for secret in self.proxy_secrets:
                text = text.replace(secret, "***")
            (self.run_dir / "proxy.log").write_text(text, encoding="utf-8")
            refused = re.findall(r"^runner proxy: denied ([^\s:]+)", text, re.MULTILINE)
            if refused:
                hosts = ", ".join(dict.fromkeys(refused))
                self.result["notes"].append(
                    f"the proxy refused {hosts}: add the hosts the task needs to"
                    " RUNNER_ALLOW_HOSTS, see proxy.log"
                )
            remove_container(self.proxy)
            self.proxy = None
        if self.run_network:
            command = ["docker", "network", "rm", self.run_network]
            removed = run(command, ROOT, NETWORK_TIMEOUT)
            # A network that a failed create never made is not worth a note.
            if removed.code != 0 and "not found" not in removed.err:
                self.result["notes"].append(f"the network {self.run_network} is not removed")
            self.run_network = None

    def prepare_image(self):
        """The image of RUNNER_IMAGE, pulled if missing, or the default one.

        Containers start by a tag of this run: a rebuild by a parallel run does not
        change the image between the checks before and after this run, and Docker does
        not remove an image while it has a tag.
        """
        if self.conf["RUNNER_IMAGE"]:
            self.image_name = self.conf["RUNNER_IMAGE"]
            found = inspect_image(self.image_name)
            if not found:
                found = self.make_image(["docker", "pull", self.image_name])
        else:
            found = self.default_image()
        tag = f"workflow-runner-run:{self.run_dir.name}"
        tagged = run(["docker", "tag", found[0], tag], ROOT, NETWORK_TIMEOUT)
        if tagged.code != 0:
            answer = "no answer" if tagged.code is None else tagged.err.strip()[-300:]
            raise RunError(f"docker cannot tag {self.image_name}: {answer}")
        self.image = tag

    def release_image(self):
        """Remove the tag of this run: an image a rebuild replaced goes with it."""
        if self.image:
            run(["docker", "image", "rm", self.image], ROOT, NETWORK_TIMEOUT)

    def default_image(self):
        """Build RUNNER_DIR of the base commit, tagged by its tree: an edit rebuilds it."""
        # The colon syntax takes the rest as a path: no ^{tree} after it.
        found = git_try("rev-parse", "--verify", "--quiet", f"{self.base}:{RUNNER_DIR}")
        tree = found.out.strip() if found.code == 0 else None
        if not tree or blob(self.base, f"{RUNNER_DIR}/Dockerfile") is None:
            raise RunError(
                f"{RUNNER_DIR}/Dockerfile is not in {self.base_name}: commit it or set RUNNER_IMAGE"
            )
        self.image_name = f"workflow-runner:{tree[:12]}"
        old = inspect_image(self.image_name)
        if old and not is_stale(old[1]):
            return old
        with tempfile.TemporaryDirectory() as folder:
            context = Path(folder) / "context.tar"
            self.git_local("archive", "--format=tar", "-o", str(context), tree)
            # Every build is from scratch: cached layers of an older build would keep an
            # old claude under a new creation time.
            command = ["docker", "build", "-t", self.image_name, "--pull", "--no-cache"]
            # By name, so the values are not in the arguments; Docker does not keep
            # these arguments in the history of the image. Both cases: apt reads only
            # http_proxy, other tools only HTTPS_PROXY.
            env = clean_env()
            for name in BUILD_PROXY:
                value = os.environ.get(name.upper()) or os.environ.get(name.lower())
                # A build container cannot reach the loopback of this machine.
                if value and not (name.lower() != "no_proxy" and is_loopback(proxy_host(value))):
                    env[name] = value
                    command += ["--build-arg", name]
            command.append("-")
            with open(context, "rb") as stdin:
                try:
                    made = self.make_image(command, stdin, env)
                except RunError:
                    if not old:
                        raise
                    # The old image still works: a run must not fail without the network.
                    self.result["notes"].append(
                        f"the rebuild of {self.image_name} failed, the old image is used:"
                        " see image-build.log"
                    )
                    return old
        if old:
            # Fails while a parallel run holds its tag: that run removes it at the end.
            run(["docker", "image", "rm", old[0]], ROOT, NETWORK_TIMEOUT)
        return made

    def make_image(self, command, stdin=subprocess.DEVNULL, env=None):
        """Pull or build the image: its (id, creation time)."""
        action = command[1]
        log(f"docker {action} {self.image_name}")
        done = run(command, ROOT, self.timeout, env, stdin=stdin)
        (self.run_dir / "image-build.log").write_text(done.out + done.err, encoding="utf-8")
        if done.code != 0:
            how = "did not end in time" if done.code is None else f"failed ({done.code})"
            raise RunError(f"docker {action} of {self.image_name} {how}: see image-build.log")
        found = inspect_image(self.image_name)
        if not found:
            raise RunError(f"docker has no image {self.image_name} after the {action}")
        return found

    def contained(self, command, workdir, mounts=(), agent=False):
        """The command, its environment and its container name, by RUNNER_ISOLATION.

        A container sees only the mounts, (path, "rw" or "ro") each at its own path:
        the clone keeps the address of its origin. Of the environment it gets HOME
        and, for the agent, the token, passed by name so that it is not in the
        arguments.
        """
        if self.isolation == "none":
            return command, clean_env(keep_token=agent), None
        self.containers += 1
        name = f"workflow-runner-{os.getpid()}-{self.containers}"
        docker = [
            "docker", "run", "--rm", "--init",
            "--name", name, "--label", f"workflow-runner={self.run_dir.name}",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--network", self.run_network or NETWORK,
            "--tmpfs", f"{CONTAINER_HOME}:rw,exec,mode=1777",
            "-e", f"HOME={CONTAINER_HOME}",
            "-w", str(workdir),
        ]  # fmt: skip
        if self.proxy:
            # Every variable explicitly: otherwise the docker client adds the owner's
            # proxy from the "proxies" of ~/.docker/config.json.
            address = f"http://{self.proxy}:{PROXY_PORT}"
            values = {
                "HTTPS_PROXY": address,
                "HTTP_PROXY": address,
                "NO_PROXY": "localhost,127.0.0.1",
                "FTP_PROXY": "",
                "ALL_PROXY": "",
            }
            for key, value in values.items():
                docker += ["-e", f"{key}={value}", "-e", f"{key.lower()}={value}"]
            # Telemetry would only add refusals.
            docker += ["-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1"]
        for path, mode in mounts:
            if ":" in str(path):
                raise RunError(f"docker cannot mount a path with a colon: {path}")
            docker += ["-v", f"{path}:{path}:{mode}"]
        env = clean_env()
        if agent:
            docker += ["-e", TOKEN]
            env[TOKEN] = self.token
        return [*docker, self.image, *command], env, name

    def load_settings(self):
        try:
            current = read_conf((ROOT / CONF).read_bytes())
        except FileNotFoundError:
            raise RunError(f"{CONF} not found") from None
        self.target = "dev" if current["BRANCH_MODEL"] == "dev" else "main"
        self.pull_request = current["MERGE_MODE"] == "pr"
        if self.pull_request:
            self.base_ref = f"refs/remotes/origin/{self.target}"
            git("fetch", "-q", "origin", f"+refs/heads/{self.target}:{self.base_ref}")
        else:
            self.base_ref = f"refs/heads/{self.target}"
        self.base = rev(self.base_ref)
        if not self.base:
            raise RunError(f"the integration branch {self.target} does not exist")
        # The integration branch as origin knows it (MERGE_MODE=local: as it is here).
        self.integration = self.base
        self.pr_target = self.target
        if self.attempt_name:
            self.load_attempt()
        elif self.accept_only:
            self.load_sandbox()
        elif self.base_name in (None, self.target):
            self.base_name = self.target
        else:
            self.find_base()
        self.result["base"] = self.base_name
        self.result["base_commit"] = self.base
        # Another branch than the integration one is the base.
        self.other_base = self.base_name != self.target

        if not self.accept_only:
            self.set_source()

        # The run follows the settings of the base commit, not of the working copy.
        # --accept-only: the base commit is in the sandbox, load_sandbox() fetched it.
        text = blob(self.base, CONF, cwd=self.inspection() if self.accept_only else ROOT)
        if text is None:
            raise RunError(f"{CONF} is not in git: the sandbox would have no workflow")
        self.conf = read_conf(text)
        for key in ("BRANCH_MODEL", "MERGE_MODE", "HOSTING"):
            if self.conf[key] != current[key]:
                raise RunError(f"{key} differs between the working copy and {self.base_name}")
        if self.conf["PROFILE"] != "project" or self.conf["CODE_DIR"] != ".":
            raise RunError("only PROFILE=project is supported")
        try:
            self.timeout = float(self.conf["RUNNER_TIMEOUT"]) * 60
        except ValueError:
            raise RunError("RUNNER_TIMEOUT is not a number") from None
        self.isolation = self.conf["RUNNER_ISOLATION"] or "none"
        if self.isolation not in ISOLATIONS:
            raise RunError(f"RUNNER_ISOLATION={self.isolation} is unknown: use none or docker")
        self.network = self.conf["RUNNER_NETWORK"] or "allowlist"
        if self.network not in NETWORKS:
            raise RunError(f"RUNNER_NETWORK={self.network} is unknown: use open or allowlist")
        self.allow_hosts = self.conf["RUNNER_ALLOW_HOSTS"].lower().split()
        for host in self.allow_hosts:
            if not re.fullmatch(HOST_PATTERN, host):
                raise RunError(f"RUNNER_ALLOW_HOSTS: {host} is not a host name")
        self.kept = self.kept_paths(self.conf["KEPT_CHECKS"])
        # The setting acts only on containers.
        self.allowlist = self.isolation == "docker" and self.network == "allowlist"
        if self.pull_request:
            command = ["bash", ".claude/scripts/workflow.sh", "hosting"]
            self.hosting = run(command, ROOT, NETWORK_TIMEOUT).out.strip()
            if not self.hosting:
                raise RunError("workflow.sh hosting gives no answer")

    @staticmethod
    def kept_paths(value):
        """The paths of KEPT_CHECKS: files or folders relative to the repository."""
        paths = []
        for item in value.split():
            # The form git prints: "./a//b/" is "a/b".
            path = posixpath.normpath(item)
            if path in (".", "..") or path.startswith(("/", "../")):
                raise RunError(f"KEPT_CHECKS: {item} is not a path inside the repository")
            paths.append(path)
        return paths

    def set_source(self):
        """Where the result of /close appears in the sandbox."""
        if self.pull_request:
            self.source, self.source_ref = self.origin, f"refs/heads/{self.branch}"
        else:
            self.source, self.source_ref = self.work, f"refs/heads/{self.target}"

    @staticmethod
    def on_origin(name):
        heads = git("ls-remote", "origin", f"refs/heads/{name}").splitlines()
        return any(line.split("\t")[-1] == f"refs/heads/{name}" for line in heads)

    def find_base(self):
        """The branch of --base: on origin first with MERGE_MODE=pr, then here."""
        name = self.base_name
        if self.pull_request:
            if self.on_origin(name):
                self.base_ref = f"refs/remotes/origin/{name}"
                git("fetch", "-q", "origin", f"+refs/heads/{name}:{self.base_ref}")
                self.base = rev(self.base_ref)
                # A pull request on top of the pull request of the base.
                self.pr_target = name
                return
        self.base_ref = f"refs/heads/{name}"
        self.base = rev(self.base_ref)
        if not self.base:
            where = "on origin or here" if self.pull_request else "here"
            if rev(f"refs/tags/{name}"):
                raise RunError(f"the base {name} is a tag, not a branch")
            raise RunError(f"the base branch {name} does not exist {where}")
        if self.pull_request:
            self.result["notes"].append(self.local_base_note(name))
        elif git_try("merge-base", "--is-ancestor", self.integration, self.base).code != 0:
            # `next` merges with --ff-only: it stops until the base is rebased.
            self.result["notes"].append(
                f"the base {name} does not contain {self.target}: rebase the task branch"
                f" onto {self.target} before the command of next"
            )

    def local_base_note(self, name):
        if self.no_pr:
            return f"the base {name} is not on origin: the pushed branch carries its commits"
        return (
            f"the base {name} is not on origin: the pull request goes to"
            f" {self.target} and carries the commits of the base"
        )

    # --- The sandbox of an earlier run (--accept-only) ---

    def task_runs(self):
        """(folder name, result) of the earlier runs of the task, the newest first.
        A finished run ends the list with a refusal: the task is delivered."""
        runs = []
        for path in self.project_dir.glob("*/result.json"):
            try:
                found = json.loads(path.read_text(encoding="utf-8"))
                stamp = path.stat().st_mtime_ns
            except (OSError, ValueError):
                continue
            # By the field: the folder of "a" is a prefix of the folders of "a-b".
            if isinstance(found, dict) and found.get("task") == self.slug:
                runs.append((stamp, path.parent.name, found))
        for _, name, found in sorted(runs, reverse=True):
            if found.get("status") == "finished":
                raise RunError(f"the run {name} has delivered {self.slug}: nothing to accept")
            yield name, found

    def find_sandbox(self):
        """The sandbox of the newest run of the task that kept one, and its result."""
        for name, found in self.task_runs():
            sandbox = Path(found["sandbox"]) if found.get("sandbox") else None
            # Only a sandbox of the runner: result.json is a file anyone may edit.
            if (
                sandbox
                and sandbox.parent == self.project_dir
                and (sandbox / "origin.git").is_dir()
                and (sandbox / "work").is_dir()
            ):
                return sandbox, found
        raise RunError(f"no kept sandbox of {self.slug}: run the agent first")

    def load_sandbox(self):
        """The base and the finished branch of the kept sandbox."""
        sandbox, found = self.find_sandbox()
        self.origin, self.work = sandbox / "origin.git", sandbox / "work"
        self.result["sandbox"] = str(sandbox)
        log(f"accept only: the sandbox {sandbox}")
        # The base of that run as its result.json names it: the agent could move the
        # branches of the sandbox and so choose the settings and the base of the checks.
        self.base = found.get("base_commit")
        commit = r"[0-9a-f]{40}|[0-9a-f]{64}"
        if not isinstance(self.base, str) or not re.fullmatch(commit, self.base):
            raise RunError(f"the sandbox {sandbox.name} has no base commit of its run")
        # The commits of the sandbox are read in the inspection repository only. Before
        # the settings, so no time limit of the run yet: the owner's objects are there.
        git(
            "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(self.origin),
            "+refs/heads/*:refs/sandbox/*", cwd=self.inspection(),
        )  # fmt: skip
        if rev(self.base, cwd=self.inspection()) != self.base:
            raise RunError(f"the sandbox {sandbox.name} has no base commit of its run")
        self.set_source()
        self.take_run_base(found)

    def take_run_base(self, found):
        """The base name of an earlier run and the target of its pull request."""
        self.base_name = found.get("base") or self.target
        if self.pull_request and self.base_name != self.target:
            if self.on_origin(self.base_name):
                self.pr_target = self.base_name
            else:
                self.result["notes"].append(self.local_base_note(self.base_name))

    # --- The attempt of an earlier run (--accept-only --base attempt/<slug>-<n>) ---

    def find_attempt_run(self):
        """The result of the newest run of the task that saved the attempt."""
        for name, found in self.task_runs():
            attempt = found.get("attempt")
            if isinstance(attempt, dict) and attempt.get("branch") == self.attempt_name:
                return name, found
        raise RunError(f"no run of {self.slug} saved {self.attempt_name}")

    def load_attempt(self):
        """The base of the run that saved the attempt, and the attempt as it saved it."""
        name, found = self.find_attempt_run()
        log(f"accept only: {self.attempt_name} of the run {name}")
        recorded = found["attempt"].get("commit")
        commit = r"[0-9a-f]{40}|[0-9a-f]{64}"
        if not isinstance(recorded, str) or not re.fullmatch(commit, recorded):
            raise RunError(
                f"the run {name} did not record the commit of {self.attempt_name}"
                f" (an older runner): go on with --base {self.attempt_name}"
            )
        self.attempt_tip = rev(f"refs/heads/{self.attempt_name}")
        if not self.attempt_tip:
            raise RunError(f"the branch {self.attempt_name} does not exist")
        if self.attempt_tip != recorded:
            raise RunError(
                f"{self.attempt_name} is not the commit the run {name} saved: the runner"
                " delivers only the attempt as it was saved"
            )
        self.base = found.get("base_commit")
        if not isinstance(self.base, str) or not re.fullmatch(commit, self.base):
            raise RunError(f"the run {name} has no base commit")
        contains = ("merge-base", "--is-ancestor", self.base, self.attempt_tip)
        if rev(self.base) != self.base or git_try(*contains).code != 0:
            raise RunError(f"{self.attempt_name} does not contain the base commit of its run")
        sandbox = Path(found["sandbox"]) if found.get("sandbox") else None
        if sandbox and sandbox.parent == self.project_dir:
            self.attempt_sandbox = sandbox
        self.take_run_base(found)
        if not self.pull_request and git_try(*contains[:2], self.integration, self.base).code:
            # `next` merges with --ff-only: it stops until the branch is rebased.
            self.result["notes"].append(
                f"{self.target} moved on after the run {name}: rebase the task branch"
                f" onto {self.target} before the command of next"
            )

    def load_attempt_card(self):
        """The card in the attempt, and the owner's copy the delivery cleans up."""
        self.card = f"{self.conf['TASKS_DIR']}/{self.slug}.md"
        self.card_file = ROOT / self.card
        in_attempt = blob(self.attempt_tip, self.card)
        last, in_sandbox = self.card_versions(self.attempt_tip)
        # The agent closed the task: the commit before the deletion holds the card.
        self.attempt_closed = in_attempt is None
        card = last if self.attempt_closed else in_attempt
        if card is None:
            raise RunError(f"{self.attempt_name} has no card {self.card}")
        if self.attempt_closed:
            # Only the closing commit of the agent deletes the card: a deletion in the
            # commit of the attempt has no Closes-Task trailer.
            deleted = git("rev-list", "-1", f"{self.base}..{self.attempt_tip}", "--", self.card)
            trailer = git(
                "log", "-1", "--format=%(trailers:key=Closes-Task,valueonly)", deleted
            ).split()
            if self.slug not in trailer:
                raise RunError(
                    f"{self.attempt_name} deletes {self.card} without the trailer"
                    f" Closes-Task: {self.slug}"
                )
        fields = card_fields(card)
        self.title = fields.get("title") or self.slug
        self.milestone = fields.get("milestone") or None
        self.tip = self.attempt_tip
        self.owner_commit = rev(f"refs/heads/{self.branch}")
        self.check_branch()
        status = git("status", "--porcelain", "--untracked-files=all", "--", self.card)
        self.card_untracked = status.startswith("??")
        edited = self.card_file.read_bytes() if status and self.card_file.exists() else None
        self.card_content = edited
        # clean_up() removes the owner's copy only if the run started with it as it is.
        self.card_edited = edited is not None and edited == in_sandbox
        self.identity = self.owner_identity()
        self.copy_attempt()

    def copy_attempt(self):
        """The source of the checks: a repository without alternates, so git in a
        container of a check finds every object."""
        self.copy_dir = tempfile.TemporaryDirectory(prefix="runner-attempt-")
        self.source = Path(self.copy_dir.name) / "attempt.git"
        git("init", "-q", "--bare", f"--object-format={self.object_format()}", str(self.source))
        ref = f"refs/heads/{self.attempt_name}"
        self.git_local("fetch", "-q", "--no-tags", str(ROOT), f"+{ref}:{ref}", cwd=self.source)
        if rev(ref, cwd=self.source) != self.attempt_tip:
            raise RunError(f"{self.attempt_name} changed during the run")

    def close_attempt(self):
        """The commit that closes the task on top of the attempt, through the owner's hooks."""
        inspect = self.inspection()
        git("update-ref", "refs/attempt/close", self.attempt_tip, cwd=inspect)
        trailers = f"Closes-Task: {self.slug}"
        if self.milestone:
            trailers += f"\nMilestone: {self.milestone}"
        made, why = self.hooked_commit(
            "close",
            "refs/attempt/close",
            (("checkout", "-q", "--detach", self.attempt_tip), ("rm", "-q", "--", self.card)),
            self.attempt_tip,
            ("-m", f"chore: close task {self.slug}", "-m", trailers),
        )
        if not made:
            raise RunError(f"the closing commit of {self.attempt_name} failed: {why}")
        self.tip = made
        # deliver() takes the task branch from INSPECTED.
        git("update-ref", INSPECTED, made, cwd=inspect)
        self.git_local(
            "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(inspect),
            f"+{INSPECTED}:refs/heads/{self.branch}", cwd=self.source,
        )  # fmt: skip

    def remove_attempt_sandbox(self):
        """The sandbox of the run that saved the attempt: the task is delivered."""
        sandbox = self.attempt_sandbox
        if sandbox and (sandbox / "origin.git").is_dir() and (sandbox / "work").is_dir():
            for path in (sandbox / "origin.git", sandbox / "work"):
                shutil.rmtree(path, ignore_errors=True)

    # --- Reading the sandbox ---
    # The agent writes the settings, the attributes, the hooks and the refs of the
    # clones, and git of the host would run the commands they name: core.fsmonitor,
    # filters, textconv, hooks. So in a clone the runner runs only rev-parse and
    # upload-pack (a fetch from it), which run none of them. Everything else reads
    # the commits in a repository of the runner, and `git status` of the work clone
    # takes a git directory of the runner.

    def inspection(self):
        """A bare repository of the runner, outside the sandbox, with the owner's objects."""
        if self.inspect_dir is None:
            self.inspect_dir = tempfile.TemporaryDirectory(prefix="runner-inspect-")
            path = Path(self.inspect_dir.name)
            git("init", "-q", "--bare", f"--object-format={self.object_format()}", str(path))
            common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
            # Objects of the agent come only by a fetch: it checks them.
            (path / "objects/info/alternates").write_text(f"{common}/objects\n")
        return Path(self.inspect_dir.name)

    @staticmethod
    def object_format():
        """sha1 or sha256: a repository of the runner reads the objects of the owner."""
        return git("rev-parse", "--show-object-format") or "sha1"

    def close_inspection(self):
        """Remove the repositories of the runner: the inspection and the copy of an attempt."""
        for name in ("inspect_dir", "copy_dir"):
            folder = getattr(self, name)
            if folder is not None:
                folder.cleanup()
                setattr(self, name, None)

    def take_tip(self):
        """Fetch the task branch of the sandbox for reading; its commit, or None."""
        if self.sandbox_ref(self.source, self.source_ref) is None:
            return None
        ref = f"+{self.source_ref}:{INSPECTED}"
        self.git_local(
            "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(self.source), ref,
            cwd=self.inspection(),
        )  # fmt: skip
        return rev(INSPECTED, cwd=self.inspection())

    def sandbox_ref(self, repo, ref):
        """The object a ref of a clone of the sandbox names, or None."""
        # ls-remote, not rev-parse: rev-parse reads the object, and a missing object
        # of a partial clone runs a fetch with the remote settings of the agent.
        listed = self.git_local("ls-remote", str(repo), ref)
        for line in listed.splitlines():
            oid, _, name = line.partition("\t")
            if name == ref:
                return oid
        return None

    def fetch_objects(self):
        """The commits of the inspected task branch, without a ref here."""
        self.git_local(
            "fetch", "-q", "--no-tags", "--no-write-fetch-head",
            str(self.inspection()), INSPECTED,
        )  # fmt: skip

    @contextmanager
    def scratch_git(self):
        """(folder, environment) of git commands on the work clone with a git directory
        of the runner: the index and the excluded files of the clone, not its settings,
        hooks or attributes."""
        found = git(
            "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir",
            cwd=self.work,
        ).splitlines()  # fmt: skip
        git_dir, common = map(Path, found)
        head = self.sandbox_ref(self.work, "HEAD")
        with tempfile.TemporaryDirectory(prefix="runner-status-") as folder:
            scratch = Path(folder) / "git"
            git("init", "-q", "--bare", f"--object-format={self.object_format()}", str(scratch))
            (scratch / "objects/info/alternates").write_text(f"{common}/objects\n")
            if head:
                (scratch / "HEAD").write_text(f"{head}\n")
            # The index and the excluded files of the clone are data, not commands.
            for path in (git_dir / "index", *git_dir.glob("sharedindex.*")):
                if path.is_file():
                    # copy2 keeps the time of the index: without it git trusts an entry
                    # written in the same second as the file and misses the change.
                    shutil.copy2(path, scratch / path.name)
            if (common / "info/exclude").is_file():
                # A template of `git init` without info/ leaves no such folder.
                (scratch / "info").mkdir(exist_ok=True)
                shutil.copyfile(common / "info/exclude", scratch / "info/exclude")
            settings = {
                "core.fsmonitor": "false",
                "core.untrackedCache": "false",
                "status.submoduleSummary": "false",
            }
            env = {"GIT_DIR": str(scratch), "GIT_WORK_TREE": str(self.work)}
            env["GIT_CONFIG_COUNT"] = str(len(settings))
            for number, (key, value) in enumerate(settings.items()):
                env[f"GIT_CONFIG_KEY_{number}"] = key
                env[f"GIT_CONFIG_VALUE_{number}"] = value
            yield folder, env

    def worktree_changes(self):
        """`git status` of the work clone without its settings, hooks and attributes."""
        with self.scratch_git() as (folder, env):
            # A dirty submodule would run git with the settings of the submodule.
            return git(
                "status", "--porcelain", "--ignore-submodules=dirty",
                cwd=folder, timeout=self.timeout, env=env,
            )  # fmt: skip

    def load_done_card(self):
        """The finished branch, its card, and the owner's copy the card came from."""
        self.card = f"{self.conf['TASKS_DIR']}/{self.slug}.md"
        self.card_file = ROOT / self.card
        self.tip = self.take_tip()
        reason = self.not_closed()
        if reason:
            name = Path(self.result["sandbox"]).name
            raise RunError(f"the task in the sandbox {name} is not finished: {reason}")
        # The image, the card and the delivery read the commits here; the tip
        # contains the base.
        self.fetch_objects()
        self.owner_commit = rev(f"refs/heads/{self.branch}")
        self.check_branch()
        last, in_sandbox = self.card_versions(self.tip)
        self.title = (card_fields(last) if last else {}).get("title") or self.slug
        status = git("status", "--porcelain", "--untracked-files=all", "--", self.card)
        self.card_untracked = status.startswith("??")
        edited = self.card_file.read_bytes() if status and self.card_file.exists() else None
        self.card_content = edited
        # clean_up() removes the owner's copy only if it is in the branch as it is.
        self.card_edited = edited is not None and edited == in_sandbox

    def card_versions(self, tip):
        """The card in base..tip: the version before the newest change (the deletion
        of a closed task) and the first version, the owner's copy the agent run
        started with. No change – None and the card at tip."""
        changes = git("rev-list", f"{self.base}..{tip}", "--", self.card).split()
        if not changes:
            return None, blob(tip, self.card)
        return blob(f"{changes[0]}^", self.card), blob(changes[-1], self.card)

    # --- The card ---

    def load_card(self):
        self.card = f"{self.conf['TASKS_DIR']}/{self.slug}.md"
        self.card_file = ROOT / self.card
        if git_try("check-ignore", "-q", self.card).code == 0:
            raise RunError(f"{self.card} is ignored by git: the workflow must be in git")
        self.owner_commit = rev(f"refs/heads/{self.branch}")
        self.check_branch()

        # The card the sandbox starts with; a base without it takes the one of the
        # integration branch.
        in_sandbox = blob(self.owner_commit or self.base, self.card)
        from_integration = not self.owner_commit and (in_sandbox is None or not self.other_base)
        committed = blob(self.integration, self.card) if from_integration else in_sandbox
        # Only an uncommitted edit counts: a clean checkout may hold an older card
        # than the task branch with the plan.
        status = git("status", "--porcelain", "--untracked-files=all", "--", self.card)
        self.card_untracked = status.startswith("??")
        edited = self.card_file.read_bytes() if status and self.card_file.exists() else None
        self.card_content = committed if edited is None else edited
        # An edit of the working copy: clean_up() restores it after the delivery.
        self.card_edited = self.card_content != committed
        # The sandbox commits the card as the first commit of the task.
        self.card_changed = self.card_content != in_sandbox
        if self.card_edited and self.owner_commit:
            raise RunError(f"{self.card} has uncommitted edits, and {self.branch} exists")
        if edited is None and from_integration and self.unpushed(self.card):
            raise RunError(f"{self.card} has commits that are not on origin: push {self.target}")
        if self.card_content is None:
            raise RunError(f"no card {self.card}")

        fields = card_fields(self.card_content)
        self.title = fields.get("title") or self.slug
        if fields.get("status") == "rejected":
            raise RunError(f"the card {self.slug} is rejected")
        if fields.get("branch", self.branch) != self.branch:
            raise RunError("a card with its own branch name is not supported")
        still_open = [
            name
            for name in re.split(r"[,\s]+", fields.get("depends", ""))
            if name and self.is_open(name)
        ]
        if still_open:
            raise RunError(f"the card depends on open tasks: {', '.join(still_open)}")

    def is_open(self, name):
        path = f"{self.conf['TASKS_DIR']}/{name}.md"
        if blob(self.base, path) is not None:
            return True
        # The base closed the task: the owner's copies of the card do not count.
        if self.other_base:
            return False
        if git("status", "--porcelain", "--", path).startswith(("??", "A")):
            return True
        return self.unpushed(path) and blob(f"refs/heads/{self.target}", path) is not None

    def unpushed(self, path):
        """Does the local integration branch change the file in commits the base lacks?"""
        local = rev(f"refs/heads/{self.target}")
        return bool(local and git("rev-list", "-1", f"{self.integration}..{local}", "--", path))

    def check_branch(self):
        if self.pull_request:
            remote = git("ls-remote", "origin", f"refs/heads/{self.branch}")
        else:
            remote = rev(f"refs/remotes/origin/{self.branch}")
        if remote:
            raise RunError(f"{self.branch} is already on origin")
        # Git cannot keep the branches "feature" and "feature/<slug>" together.
        if rev("refs/heads/feature"):
            raise RunError(f"the branch feature does not let git create {self.branch}")
        if not self.owner_commit:
            return
        if self.checked_out():
            raise RunError(f"{self.branch} is checked out: switch to {self.target} first")
        if self.accept_only:
            # The delivery moves the branch forward only.
            if git_try("merge-base", "--is-ancestor", self.owner_commit, self.tip).code != 0:
                raise RunError(f"{self.branch} here is not in the branch of the sandbox")
            return
        # The agent would work without the changes of the base.
        contains = ("merge-base", "--is-ancestor", self.base, self.owner_commit)
        if self.other_base and git_try(*contains).code != 0:
            raise RunError(f"{self.branch} does not contain the base {self.base_name}")
        changed = git("diff", "--name-only", f"{self.base}...{self.owner_commit}")
        if set(changed.splitlines()) - {self.card}:
            raise RunError(f"{self.branch} already changes more than the card")

    def checked_out(self):
        trees = git("worktree", "list", "--porcelain").splitlines()
        return f"branch refs/heads/{self.branch}" in trees

    # --- Checks ---

    def load_checks(self):
        self.accept_file = ROOT / self.conf["TASKS_DIR"] / f"{self.slug}.accept.sh"
        # In memory only until the agent is stopped: it could read or edit a copy.
        self.accept = self.accept_file.read_bytes() if self.accept_file.exists() else None
        # The task check first: it is usually faster, and a refusal comes sooner.
        if self.accept:
            self.result["checks"].append(
                {"name": "task", "before": None, "after": None, "failed": None}
            )
        if self.conf["RUNNER_CHECK"]:
            self.result["checks"].append({"name": "project", "before": None, "after": None})
        if not self.result["checks"]:
            raise RunError(f"nothing to accept with: no RUNNER_CHECK, no {self.accept_file.name}")
        if self.accept_only and self.accept is None:
            raise RunError(f"--accept-only checks a script: no {self.accept_file.name}")
        self.mark_file = self.accept_file.with_name(f"{self.slug}.accept.ok")
        if self.accept is not None:
            self.check_mark()

    def check_mark(self):
        """The script runs only as it was after the second opinion."""
        hint = f"run .claude/scripts/workflow.sh accept-ok {self.slug} after the second opinion"
        if not self.mark_file.exists():
            raise RunError(f"no {self.mark_file.name}: {hint}", "accept-unreviewed")
        words = self.mark_file.read_text(encoding="utf-8", errors="replace").split()
        if not words or words[0].lower() != hashlib.sha256(self.accept).hexdigest():
            raise RunError(
                f"{self.accept_file.name} changed after {self.mark_file.name}: {hint}",
                "accept-unreviewed",
            )

    def run_check(self, check, checkout, stage):
        log(f"{check['name']} check, {stage} the run")
        with tempfile.TemporaryDirectory() as folder:
            if check["name"] == "project":
                command = ["bash", "-c", self.conf["RUNNER_CHECK"]]
            else:
                script = Path(folder) / "accept.sh"
                script.write_bytes(self.accept)
                command = ["bash", str(script)]
            command, env, name = self.contained(
                command, checkout, [(checkout, "rw"), (folder, "ro")]
            )
            done = run(command, checkout, self.timeout, env, name)
        check[stage] = "timeout" if done.code is None else done.code
        self.check_logs.append((f"check-{check['name']}-{stage}.log", done.out + done.err))
        if check["name"] == "task":
            self.marks[stage] = read_marks(f"{done.out}\n{done.err}")
            check["failed"] = self.failed_lines()
        if name and done.code == DOCKER_FAILED:
            # Not a verdict of the check: it did not run.
            raise RunError(f"docker cannot run the {check['name']} check: see its log")
        return check[stage]

    def run_checks(self, source, commit, stage, judge=lambda check, code: None):
        """Run every check in a fresh clone of source at the commit."""
        checkout = self.run_dir / f"check-{stage}"
        # Git of the host writes the files: the attributes of the base, not of the
        # agent, pick filters and line ends; no hooks of the owner or of the clone.
        quiet = {"GIT_ATTR_SOURCE": self.base}

        def host_git(*args, cwd=ROOT):
            self.git_local("-c", f"core.hooksPath={os.devnull}", *args, cwd=cwd, env=quiet)

        host_git("clone", "-q", "--no-checkout", str(source), str(checkout))
        try:
            for check in self.result["checks"]:
                # The same files for each check, whatever the previous one left.
                host_git("checkout", "-q", "--force", "--detach", commit, cwd=checkout)
                host_git("clean", "-qffdx", cwd=checkout)
                judge(check, self.run_check(check, checkout, stage))
        finally:
            shutil.rmtree(checkout, ignore_errors=True)

    def failed_lines(self):
        """`failed` of the task check: None for a script without check lines."""
        if not any(self.marks.values()):
            return None
        return {
            stage: (self.marks[stage] or {"new": [], "keep": []}) if stage in self.marks else None
            for stage in ("before", "after")
        }

    def judge_before(self, check, code):
        """A check that cannot tell the base from the result proves nothing."""
        if check["name"] == "project":
            if code != 0:
                raise RunError(f"RUNNER_CHECK does not pass before the run ({code})")
            return
        if code in ("timeout", 126, 127):
            raise RunError(f"the task check cannot run ({code})")
        marks = self.marks.get("before")
        if marks is None:
            if code == 0:
                raise RunError("the task check passes before the run, so it proves nothing")
            return
        if marks["keep"]:
            raise RunError(
                "[keep] lines fail before the run: " + "; ".join(marks["keep"]), "accept-broken"
            )
        if not marks["new"]:
            raise RunError("no [new] line fails before the run", "accept-broken")
        if code == 0:
            raise RunError(
                "the task check exits with 0 before the run, though [new] lines fail",
                "accept-broken",
            )

    # --- The agent ---

    def git_local(self, *args, cwd=ROOT, env=None):
        """Git work that grows with the repository: no network limit."""
        return git(*args, cwd=cwd, timeout=self.timeout, env=env)

    def prepare_sandbox(self):
        self.result["sandbox"] = str(self.run_dir)
        git("init", "-q", "--bare", str(self.origin))
        # A fetch, not a local clone: that one would share files with the owner's .git.
        base = f"{self.base_ref}:refs/heads/{self.target}"
        self.git_local("fetch", "-q", str(ROOT), base, cwd=self.origin)
        git("symbolic-ref", "HEAD", f"refs/heads/{self.target}", cwd=self.origin)
        # /close pushes with options when HOSTING=gitlab.
        git("config", "receive.advertisePushOptions", "true", cwd=self.origin)
        self.git_local("clone", "-q", str(self.origin), str(self.work))
        self.identity = self.owner_identity()
        for key, value in self.identity.items():
            git("config", key, value, cwd=self.work)
        if self.owner_commit:
            ref = f"refs/heads/{self.branch}"
            git("fetch", "-q", str(ROOT), f"{ref}:{ref}", cwd=self.work)
            git("switch", "-q", self.branch, cwd=self.work)
        else:
            # No upstream: otherwise `git branch -d` in /close compares with origin.
            git("switch", "-q", "--no-track", "-c", self.branch, cwd=self.work)
        if self.card_changed:
            path = self.work / self.card
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.card_content)
            git("add", "--", self.card, cwd=self.work)
            git("commit", "-q", "-m", f"docs: card {self.slug}", cwd=self.work)
        # Before the agent: the clone is still the runner's own.
        self.start = rev("HEAD", cwd=self.work)
        # The snapshot of the attempt may start at it: the card commit is only here.
        self.take_sandbox_commit(self.work, "HEAD", "start")

    def owner_identity(self):
        """user.name and user.email of the owner for the commits of the runner."""
        identity = {}
        if self.isolation == "docker":
            # A container has neither the variables nor the passwd entry git could
            # take the identity from: give it the one git uses here.
            ident = git_try("var", "GIT_AUTHOR_IDENT").out.strip()
            found = re.fullmatch(r"(.*) <(.*)> \d+ [+-]\d{4}", ident)
            if found:
                identity = dict(zip(("user.name", "user.email"), found.groups()))
        for key in ("user.name", "user.email"):
            done = git_try("config", key)
            if done.code == 0:
                identity[key] = done.out.strip()
        return {key: value for key, value in identity.items() if value}

    def unfinished(self, last):
        """Why the task is not finished yet, or None."""
        if last is None:
            return "the agent gave no result"
        if last.get("is_error"):
            return "the agent ended with an error"
        self.tip = self.take_tip()
        return self.not_closed()

    def not_closed(self):
        """Why the task branch at self.tip is not a closed task, or None."""
        if self.worktree_changes():
            return "uncommitted changes are left"
        if not self.tip or self.tip == self.base:
            return "the task branch is not closed"
        inspect = self.inspection()
        if blob(self.tip, self.card, cwd=inspect) is not None:
            return "the card is not deleted"
        if git_try("merge-base", "--is-ancestor", self.base, self.tip, cwd=inspect).code != 0:
            return "the result does not contain the base commit"
        return None

    @property
    def prompt(self):
        # --runner: /go pushes the branch but leaves the delivery to the runner.
        return f"/go {self.slug} --runner"

    def run_agent(self):
        """Run /go until the task is finished, the agent stops or the time is over."""
        command = [
            "claude", "-p", self.prompt,
            "--permission-mode", "auto",
            "--permission-prompts", "none",
            "--strict-mcp-config",
            "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip
        command, env, name = self.contained(
            command, self.work, [(self.work, "rw"), (self.origin, "rw")], agent=True
        )
        self.result["log"] = str(self.log_file)
        log(f"{self.prompt}, log: {self.log_file}")
        deadline = time.monotonic() + self.timeout
        last = None
        with open(self.log_file, "wb") as out, open(self.log_file, "rb") as events:
            process = subprocess.Popen(
                command,
                cwd=self.work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            tree = ProcessTree(process)
            tail = b""
            try:
                while True:
                    # Order matters: output written before the exit is still read.
                    exited = process.poll() is not None
                    tail += events.read()
                    *lines, tail = tail.split(b"\n")
                    if exited:
                        lines.append(tail)
                    results = [event for event in map(self.read_event, lines) if event]
                    if results:
                        last = results[-1]
                        self.keep_result(last)
                    if results or exited:
                        reason = self.unfinished(last)
                        if reason is None:
                            return
                        if exited:
                            if name and process.returncode == DOCKER_FAILED:
                                raise RunError("docker cannot run the agent: see the log")
                            raise self.agent_error("stopped", reason, last)
                    if time.monotonic() > deadline:
                        reason = f"no finished task in {self.timeout / 60:g} min"
                        raise self.agent_error("timeout", reason, last)
                    tree.refresh()
                    time.sleep(POLL)
            finally:
                try:
                    tree.stop()
                finally:
                    remove_container(name)
                    self.agent_stopped = True
                    self.hide_token(self.log_file)

    def mask(self, text):
        """The agent may print its environment: nothing the runner keeps shows a secret."""
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text

    def hide_token(self, path):
        if self.secrets and path.exists():
            text = path.read_text(encoding="utf-8", errors="surrogateescape")
            if any(secret in text for secret in self.secrets):
                path.write_text(self.mask(text), encoding="utf-8", errors="surrogateescape")

    def read_event(self, line):
        """Note the facts of one log line; return it if it is a result."""
        event = parse_event(line)
        if event is None:
            return None
        if event.get("type") == "system" and event.get("subtype") == "init":
            source = event.get("apiKeySource")
            if source != "none":
                raise RunError(f"claude uses an API key ({source}), not the subscription")
        if event.get("type") == "rate_limit_event":
            self.result["rate_limit"] = event.get("rate_limit_info")
        if event.get("type") == "assistant":
            self.note_steps(event.get("message"))
        return event if event.get("type") == "result" else None

    def note_tokens(self):
        """After the agent: a run without an agent has no log and keeps None."""
        if self.log_file.exists():
            self.result["tokens"] = count_tokens(self.log_file)

    def note_steps(self, message):
        """Note the STEPS among the Skill calls of an assistant message."""
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else ():
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_use"
                and block.get("name") == "Skill"
                and isinstance(block.get("input"), dict)
                and block["input"].get("skill") in STEPS
            ):
                self.steps.add(block["input"]["skill"])

    def keep_result(self, event):
        self.result["report"] = event.get("result")
        self.result["cost_usd"] = event.get("total_cost_usd")
        self.result["permission_denials"] = event.get("permission_denials") or []

    def agent_error(self, status, reason, last):
        limit = self.result["rate_limit"] or {}
        if limit.get("status") == "rejected" and last and last.get("is_error"):
            return RunError("the subscription limit is used up", "limit")
        return RunError(reason, status)

    # --- After the run ---

    def accept_result(self):
        self.run_checks(self.source, self.tip, "after")
        failed = []
        for check in self.result["checks"]:
            lines = (check.get("failed") or {}).get("after") or {"new": [], "keep": []}
            texts = [f"[{mark}] {text}" for mark in ("new", "keep") for text in lines[mark]]
            if check["after"] != 0 or texts:
                failed.append(f"{check['name']} ({'; '.join(texts)})" if texts else check["name"])
        if failed:
            raise RunError(f"failed checks: {', '.join(failed)}", "check-failed")

    def tree_changes(self):
        """[(status, path)] of the files of the base the task branch changed: M, D or T.
        No renames: a renamed file is a deleted one. New files are left out."""
        listed = self.git_local(
            "diff", "--name-status", "-z", "--no-renames", "--diff-filter=MDT",
            self.base, self.tip, cwd=self.inspection(),
        )  # fmt: skip
        fields = listed.split("\0")
        return list(zip(fields[0::2], fields[1::2]))

    def find_changed_tests(self, changes):
        """changed_tests of the result: deleted test files and changed assertions."""
        found = []
        for status, path in changes:
            if not is_test_file(path):
                continue
            if status == "D":
                found.append({"file": path, "change": "deleted"})
                continue
            diff = self.git_local(
                "diff", "-U0", "--no-ext-diff", "--no-textconv", "--no-color",
                self.base, self.tip, "--", f":(literal){path}", cwd=self.inspection(),
            )  # fmt: skip
            # The lines after the first hunk header: the header names the files.
            _, _, hunks = diff.partition("\n@@")
            removed = [line for line in hunks.splitlines() if line.startswith("-")]
            if any(word in line for line in removed for word in ASSERT_WORDS):
                found.append({"file": path, "change": "assertions"})
        return found

    def check_kept(self, changes):
        """The task branch leaves the files of KEPT_CHECKS in the base as they are."""
        touched = [
            path
            for _, path in changes
            if any(path == kept or path.startswith(f"{kept}/") for kept in self.kept)
        ]
        if touched:
            raise RunError(
                f"the task branch changes kept checks: {', '.join(touched)}",
                "kept-check-changed",
            )

    def check_steps(self):
        """The agent called every step of STEPS: /go skips none to save time."""
        missing = [f"/{step}" for step in STEPS if step not in self.steps]
        if missing:
            raise RunError(
                f"the agent skipped {', '.join(missing)}: no Skill call in the log",
                "incomplete",
            )

    def check_secret(self, tip=None):
        """The branch goes to the hosting: it must not carry the token."""
        if not self.token:
            return
        tip = tip or self.tip
        # The raw objects, not `git log -p`: no textconv, no re-encoding, no signatures.
        inspect = self.inspection()
        objects = self.git_local(
            "rev-list", "--objects", "--no-object-names", f"{self.base}..{tip}",
            cwd=inspect,
        )  # fmt: skip
        with tempfile.TemporaryFile() as names:
            names.write(f"{objects}\n".encode())
            names.seek(0)
            shown = git_try("cat-file", "--batch", cwd=inspect, timeout=self.timeout, stdin=names)
        if shown.code != 0:
            raise RunError(f"git cat-file cannot read the commits of the task: {shown.err[-500:]}")
        if self.token in shown.out:
            raise RunError(f"the commits of the task contain {TOKEN}")
        # A message in another charset, UTF-7 for one, keeps the token out of the raw
        # bytes, and the hosting decodes it back.
        header = self.git_local(
            "log", "--no-show-signature", "--format=%H %e", f"{self.base}..{tip}",
            cwd=inspect,
        )  # fmt: skip
        for line in header.splitlines():
            commit, _, encoding = line.partition(" ")
            if encoding and encoding.lower().replace("-", "") != "utf8":
                raise RunError(f"the commit {commit[:12]} of the task is in {encoding}, not UTF-8")

    def deliver(self):
        """Bring the result into the owner's repository as the task branch."""
        self.fetch_objects()
        if self.checked_out():
            raise RunError(f"{self.branch} was checked out during the run")
        moved = git_try(
            "update-ref", f"refs/heads/{self.branch}", self.tip, self.owner_commit or NO_OBJECT
        )
        if moved.code != 0:
            raise RunError(f"{self.branch} changed during the run")
        self.result["branch"] = self.branch
        self.result["commits"] = git(
            "log", "--reverse", "--format=%h %s", f"{self.base}..{self.tip}"
        ).splitlines()
        if self.pull_request and self.no_pr:
            # A task of a batch: the pull request of the batch branch finishes it.
            self.push_branch()
        elif self.pull_request:
            self.open_pull_request()
            self.result["next"] = (
                f".claude/scripts/workflow.sh finish-merge {self.branch} {self.target}"
            )
        else:
            self.result["next"] = (
                f"git switch {self.target} && git merge --ff-only {self.branch}"
                f" && git branch -d {self.branch}"
            )

    def push_branch(self, options=()):
        """Push the task branch to origin; the push output of the hosting."""
        # The empty lease: the push is refused if the branch has appeared on origin.
        ref = f"refs/heads/{self.branch}"
        pushed = git_try(
            "push", "-u", f"--force-with-lease={ref}:", *options, "origin", f"{ref}:{ref}",
            timeout=self.timeout,  # a pre-push hook of the owner may run the tests
        )  # fmt: skip
        if pushed.code is None:
            raise RunError(f"{self.branch} is here, but the push did not end in time")
        if pushed.code != 0:
            raise RunError(f"{self.branch} is here, but not pushed: {pushed.err.strip()[-500:]}")
        log(f"{self.branch} is pushed")
        return pushed.err

    def open_pull_request(self):
        options = []
        if self.hosting == "gitlab":
            for option in (
                "create",
                f"target={self.pr_target}",
                "remove_source_branch",
                f"title={self.title}",
            ):
                options += ["-o", f"merge_request.{option}"]
        pushed = self.push_branch(options)
        answer = pushed
        if self.hosting == "github" and shutil.which("gh"):
            command = [
                "gh", "pr", "create",
                "--base", self.pr_target, "--head", self.branch,
                "--title", self.title, "--body", self.description(),
            ]  # fmt: skip
            created = run(command, ROOT, NETWORK_TIMEOUT, git_env())
            answer = created.out
            if created.code != 0:
                self.result["notes"].append(f"gh failed: {created.err.strip()[-300:]}")
        opened = re.search(r"https?://\S+/(pull|merge_requests)/\d+", answer)
        if opened:
            self.result["pull_request"] = opened.group(0)
        else:
            # The hosting prints a link that creates the pull request.
            link = re.search(r"https?://\S+", pushed)
            note = f"{self.branch} is pushed, open the pull request by hand"
            if self.pr_target != self.target:
                # The link of the hosting targets the default branch, not the base.
                note += f" with the target {self.pr_target}"
            self.result["notes"].append(f"{note}: {link.group(0)}" if link else note)

    def description(self):
        # Without the agent's report: it may name local paths.
        commits = "\n".join(f"- {line}" for line in self.result["commits"])
        checks = "\n".join(f"- {check['name']}: passed" for check in self.result["checks"])
        return (
            f"{self.title}\n\nCommits:\n\n{commits}\n\nChecks:\n\n{checks}\n\n"
            f"When squashing, keep `Closes-Task: {self.slug}` as the last line."
        )

    def remove_clones(self):
        for path in (self.origin, self.work):
            shutil.rmtree(path, ignore_errors=True)
        self.result["sandbox"] = None

    def clean_up(self):
        """Remove what is kept elsewhere: the card in the branch, the script in the log."""
        self.remove_clones()
        if self.card_edited and self.same_as_before(self.card_file, self.card_content):
            if self.card_untracked:
                self.card_file.unlink()
            else:
                # A dirty card would block the merge of the branch that deletes it.
                git("restore", "--staged", "--worktree", "--", self.card)
        if self.accept is not None and self.same_as_before(self.accept_file, self.accept):
            self.accept_file.unlink()
            # The mark of a removed script marks nothing.
            self.mark_file.unlink(missing_ok=True)

    def same_as_before(self, path, content):
        if path.exists() and path.read_bytes() == content:
            return True
        self.result["notes"].append(f"{path.name} changed during the run, kept as is")
        return False

    def execute(self):
        self.lock()
        self.load_settings()
        if self.isolation == "docker":
            warning = git_warning()
            if warning:
                log(warning)
                self.result["notes"].append(warning)
        if self.attempt_name:
            self.load_attempt_card()
        elif self.accept_only:
            self.load_done_card()
        else:
            self.load_card()
        self.load_checks()
        self.prepare_isolation()
        if self.attempt_name:
            self.run_checks(self.source, self.base, "before", self.judge_before)
            if self.attempt_closed:
                # The agent closed the task: deliver() takes the attempt from INSPECTED.
                git("update-ref", INSPECTED, self.attempt_tip, cwd=self.inspection())
            else:
                self.close_attempt()
        elif self.accept_only:
            # The sandbox holds the work of the agent: it stays until the delivery.
            self.run_checks(self.origin, self.base, "before", self.judge_before)
        else:
            self.run_agent_in_sandbox()
        # Before the checks: their containers must not get the token either.
        self.check_secret()
        # Before the checks too: a changed kept check makes their answer worthless.
        changes = self.tree_changes()
        self.result["changed_tests"] = self.find_changed_tests(changes)
        self.check_kept(changes)
        self.accept_result()
        if not self.accept_only:
            self.check_steps()
        self.deliver()
        self.result["status"] = "finished"
        try:
            self.remove_attempt_sandbox()
            self.clean_up()
        except (RunError, OSError) as error:
            # A failed clean-up does not undo a delivered task.
            self.result["notes"].append(f"clean-up failed: {error}")

    def run_agent_in_sandbox(self):
        self.check_login()
        self.prepare_sandbox()
        try:
            self.run_checks(self.origin, self.base, "before", self.judge_before)
        except BaseException:
            # The agent did not start: the clones hold nothing to look at.
            self.remove_clones()
            raise
        self.run_agent()

    # --- The attempt ---
    # An agent run that delivered nothing leaves its work in a local branch
    # attempt/<slug>-<n>: the commits of the sandbox and a commit of the uncommitted
    # files. The files are read without the settings, hooks and attributes of the
    # clone; the commit runs the owner's hooks, in a container with docker.

    def save_attempt(self):
        """Keep the work of the agent: result "attempt" names the branch and the diff."""
        if (
            not self.agent_stopped
            or self.accept_only
            or self.result["status"] == "finished"
            or self.result["branch"]
            or not self.start
        ):
            return
        log("saving the attempt")
        inspect = self.inspection()
        head = self.take_sandbox_commit(self.work, "HEAD", "head") or self.start
        snapshot = self.snapshot(head)
        trees = git("rev-parse", f"{snapshot}^{{tree}}", f"{head}^{{tree}}", cwd=inspect)
        dirty = len(set(trees.split())) > 1
        # The uncommitted files belong to HEAD; a clean copy keeps the newest commits.
        commit = head if dirty else self.agent_commit(head)
        if commit == self.start and not dirty:
            log("the agent left no work")
            return
        number = self.attempt_number()
        name = f"attempt/{self.slug}-{number}"
        made, why = self.commit_attempt(commit, snapshot, number) if dirty else (None, None)
        # Without the commit of the attempt the branch keeps the commits of the agent.
        tip = None
        for candidate in (made, commit if commit != self.start else None):
            if not candidate:
                continue
            try:
                self.check_secret(candidate)
            except RunError as error:
                why = str(error)
                continue
            tip = candidate
            break
        diff = self.write_diff(commit, snapshot) if dirty and tip != made else None
        if tip:
            git("update-ref", "refs/attempt/tip", tip, cwd=inspect)
            self.git_local(
                "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(inspect),
                "refs/attempt/tip",
            )  # fmt: skip
            moved = git_try("update-ref", f"refs/heads/{name}", tip, NO_OBJECT)
            if moved.code != 0:
                raise RunError(f"git cannot create {name}: {moved.err.strip()[-300:]}")
        if not tip and not diff:
            self.result["notes"].append(f"the attempt is not saved: {why}")
            return
        self.result["attempt"] = {
            "branch": name if tip else None,
            "diff": str(diff) if diff else None,
            # --accept-only --base delivers the attempt only as it is saved here.
            "commit": tip,
        }
        if why:
            self.result["notes"].append(f"the uncommitted work is not committed: {why}")
        if tip:
            self.result["notes"].append(
                f"the work of the agent is in {name}: to go on from it, run"
                f" `python3 .claude/scripts/runner.py {self.slug} --base {name}`"
            )
        else:
            self.result["notes"].append(f"the uncommitted work of the agent is in {diff}")

    def take_sandbox_commit(self, repo, ref, name):
        """Fetch a ref of a clone of the sandbox to refs/attempt/<name>; its commit or None."""
        if self.sandbox_ref(repo, ref) is None:
            return None
        inspect = self.inspection()
        fetched = git_try(
            "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(repo),
            f"+{ref}:refs/attempt/{name}", cwd=inspect, timeout=self.timeout,
        )  # fmt: skip
        return rev(f"refs/attempt/{name}", cwd=inspect) if fetched.code == 0 else None

    def agent_commit(self, head):
        """The newest commit of the agent: HEAD, the task branch or the result branch."""
        candidates = (
            (head, None, None),
            (None, self.work, f"refs/heads/{self.branch}"),
            (None, self.source, self.source_ref),
        )
        for number, (commit, repo, ref) in enumerate(candidates):
            commit = commit or self.take_sandbox_commit(repo, ref, f"candidate-{number}")
            if commit and commit not in (self.start, self.base):
                return commit
        return head

    def attempt_number(self):
        """The next free number among the local branches attempt/<slug>-<n>."""
        refs = git("for-each-ref", "--format=%(refname)", "refs/heads/attempt/").splitlines()
        pattern = rf"refs/heads/attempt/{re.escape(self.slug)}-([0-9]+)"
        found = [re.fullmatch(pattern, ref) for ref in refs]
        return max((int(match.group(1)) for match in found if match), default=0) + 1

    def snapshot(self, parent):
        """A commit in the inspection repository: parent plus the files of the work
        clone, tracked and not ignored ones, as they are on disk."""
        with self.scratch_git() as (folder, env):
            listed = self.git_bytes("ls-files", "-z", "-s", cwd=folder, env=env)
            others = self.git_bytes(
                "ls-files", "-z", "--others", "--exclude-standard", cwd=folder, env=env
            )
        links = {}
        paths = []
        for entry in listed.split(b"\0"):
            if not entry:
                continue
            info, _, path = entry.partition(b"\t")
            mode, oid, _stage = info.split(b" ")
            if mode == b"160000":
                links[path] = oid
            paths.append(path)
        # An untracked folder with its own repository ends with a slash: not a file.
        paths += [path for path in others.split(b"\0") if path and not path.endswith(b"/")]
        with tempfile.TemporaryFile() as stream:
            changes = []
            mark = 0
            for path in dict.fromkeys(paths):
                found = self.read_work_file(path)
                if found is None and path in links and self.is_folder(path):
                    changes.append(b"M 160000 " + links[path] + b" " + quote_path(path))
                if found is None:
                    continue
                mode, data = found
                mark += 1
                stream.write(b"blob\nmark :%d\ndata %d\n" % (mark, len(data)) + data + b"\n")
                changes.append(b"M %s :%d %s" % (mode, mark, quote_path(path)))
            message = b"snapshot of the work clone\n"
            stream.write(
                b"commit refs/attempt/snapshot\n"
                b"committer runner <runner> 0 +0000\n"
                b"data %d\n%s" % (len(message), message)
                + b"from " + parent.encode() + b"\ndeleteall\n"
                + b"".join(change + b"\n" for change in changes)
                + b"\n"
            )
            stream.seek(0)
            done = git_try(
                "fast-import", "--quiet", "--force", cwd=self.inspection(),
                timeout=self.timeout, stdin=stream,
            )  # fmt: skip
        if done.code != 0:
            raise RunError(f"git fast-import failed: {done.err.strip()[-300:]}")
        return rev("refs/attempt/snapshot", cwd=self.inspection())

    def work_path(self, path):
        """The path of a file of the work clone, or None if it leaves the clone or
        passes through a link or the git directory."""
        parts = path.split(b"/")
        if path.startswith(b"/") or any(
            part in (b"", b".", b"..") or part.lower() == b".git" for part in parts
        ):
            return None
        folder = bytes(self.work)
        for part in parts[:-1]:
            folder = os.path.join(folder, part)
            try:
                if not stat.S_ISDIR(os.lstat(folder).st_mode):
                    return None
            except OSError:
                return None
        return os.path.join(folder, parts[-1])

    def is_folder(self, path):
        full = self.work_path(path)
        try:
            return full is not None and stat.S_ISDIR(os.lstat(full).st_mode)
        except OSError:
            return False

    def read_work_file(self, path):
        """(mode, bytes) of a file or a link of the work clone; None for anything else."""
        full = self.work_path(path)
        if full is None:
            return None
        try:
            info = os.lstat(full)
            if stat.S_ISLNK(info.st_mode):
                return b"120000", os.readlink(full)
            if not stat.S_ISREG(info.st_mode):
                return None
            # No link and no FIFO between the lstat and the read.
            handle = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            return None
        with os.fdopen(handle, "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                return None
            data = file.read()
        return (b"100755" if info.st_mode & 0o100 else b"100644"), data

    def git_bytes(self, *args, cwd, env):
        """The raw output of a git command: paths need not be UTF-8."""
        done = subprocess.run(
            ["git", *args], cwd=cwd, env=git_env(env), stdin=subprocess.DEVNULL,
            capture_output=True, timeout=self.timeout, check=False,
        )  # fmt: skip
        if done.returncode != 0:
            message = done.stderr.decode("utf-8", "replace").strip()[-300:]
            raise RunError(f"git {args[0]} failed: {message}")
        return done.stdout

    def commit_attempt(self, parent, snapshot, number):
        """Commit the snapshot on parent through the owner's hooks: (commit, None) or
        (None, why not)."""
        log(f"commit of attempt/{self.slug}-{number}")
        return self.hooked_commit(
            "attempt",
            "refs/attempt/snapshot",
            (("checkout", "-q", "--detach", snapshot), ("reset", "-q", "--soft", parent)),
            parent,
            (
                "-m", f"chore: attempt {number} of {self.slug}",
                "-m", f"The uncommitted work of the agent after: {self.result['status']}.",
                "-m", f"Task: {self.slug}",
            ),
        )  # fmt: skip

    def hooked_commit(self, name, ref, steps, parent, messages):
        """A commit through the owner's hooks in a clone of ref of the inspection
        repository: the steps run without hooks, then `git commit` with the messages.
        (commit, None) or (None, why not); the log is <name>-commit.log."""
        clone = self.run_dir / name
        inspect = self.inspection()
        empty = git("hash-object", "-t", "tree", "--stdin", cwd=inspect)
        # No attributes of the files of the agent, and no hooks but the commit's.
        quiet = {"GIT_ATTR_SOURCE": empty}
        hooks = git("rev-parse", "--path-format=absolute", "--git-path", "hooks")
        copied = self.run_dir / f"{name}-hooks"
        try:
            if self.isolation == "docker" and Path(hooks).is_dir():
                # A hook linked to a file outside the mount would be missing in the
                # container, and git skips a missing hook: copy the files the links name.
                shutil.copytree(hooks, copied, symlinks=False, ignore_dangling_symlinks=True)
                hooks = str(copied)
            git("init", "-q", f"--object-format={self.object_format()}", str(clone))
            self.git_local(
                "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(inspect),
                f"+{ref}:{ref}", cwd=clone,
            )  # fmt: skip
            for args in steps:
                git(
                    "-c", f"core.hooksPath={os.devnull}", *args,
                    cwd=clone, timeout=self.timeout, env=quiet,
                )  # fmt: skip
            command = ["env", f"GIT_ATTR_SOURCE={empty}", "git"]
            command += ["-c", f"core.hooksPath={hooks}"]
            for key, value in self.identity.items():
                command += ["-c", f"{key}={value}"]
            command += ["commit", "-q", *messages]
            mounts = [(clone, "rw")] + ([(hooks, "ro")] if Path(hooks).is_dir() else [])
            command, env, container = self.contained(command, clone, mounts)
            log(f"{name} commit with the hooks {hooks}")
            try:
                done = run(command, clone, self.timeout, env, container)
            except Interrupted as error:
                return None, f"the runner got {error} during the commit"
            (self.run_dir / f"{name}-commit.log").write_text(
                self.mask(done.out + done.err), encoding="utf-8"
            )
            if done.code is None:
                return None, f"the commit did not end in {self.timeout / 60:g} min"
            if done.code != 0:
                return None, f"the commit failed ({done.code}): see {name}-commit.log"
            # The hooks may run the code of the agent: the clone is a sandbox now.
            made = self.take_sandbox_commit(clone, "HEAD", "made")
            if not made or made == parent:
                return None, "the commit left no new commit"
            return made, None
        except (RunError, OSError) as error:
            return None, str(error)
        finally:
            shutil.rmtree(clone, ignore_errors=True)
            shutil.rmtree(copied, ignore_errors=True)

    def write_diff(self, parent, snapshot):
        """attempt.diff: the uncommitted work as a patch, without the token."""
        try:
            self.check_secret(snapshot)
            mode = "--binary"
        except RunError:
            # A binary patch would carry the token in base85, out of reach of mask().
            mode = "--text"
        patch = self.git_bytes(
            "diff", "--full-index", "--no-textconv", "--no-ext-diff", "--no-color", mode,
            parent, snapshot, cwd=self.inspection(), env=None,
        )  # fmt: skip
        path = self.run_dir / "attempt.diff"
        text = patch.decode("utf-8", "surrogateescape")
        path.write_bytes(self.mask(text).encode("utf-8", "surrogateescape"))
        return path

    def save(self):
        """Write what could not be on disk while the agent worked, then the result."""
        if (self.agent_stopped or self.accept_only) and self.accept is not None:
            (self.run_dir / "accept.sh").write_bytes(self.accept)
        for name, text in self.check_logs:
            (self.run_dir / name).write_text(self.mask(text), encoding="utf-8")
        self.result["seconds"] = round(time.monotonic() - self.started)
        text = self.mask(json.dumps(self.result, ensure_ascii=False, indent=2))
        # The report may hold half of a surrogate pair, and the locale may not be UTF-8.
        text = text.encode("utf-8", "replace").decode("utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        (self.run_dir / "result.json").write_text(text + "\n", encoding="utf-8")
        print(text)


def parse_event(line):
    """The event of one log line; None for any other text, stderr of the agent for one."""
    try:
        event = json.loads(line)
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def count_tokens(path):
    """`tokens` of the result from the log of the agent; None if the agent did not start."""
    started = False
    models = {}
    messages = {}
    with open(path, "rb") as lines:
        for number, line in enumerate(lines):
            event = parse_event(line) or {}
            kind = event.get("type")
            started = started or kind in ("system", "assistant", "result")
            if kind == "result":
                usage = event.get("modelUsage")
                # The usage of the whole session: a later result replaces, not adds.
                if usage and isinstance(usage, dict):
                    models = usage
            elif kind == "assistant" and isinstance(event.get("message"), dict):
                message = event["message"]
                name = message.get("id")
                # One message comes as several events with one id.
                messages[name if isinstance(name, str) else number] = message.get("usage")
    if not started:
        return None
    source, found = ("result", models) if models else ("log", messages)
    usages = [usage for usage in found.values() if isinstance(usage, dict)]
    tokens = {}
    for field, key in TOKEN_KEYS[source].items():
        values = [usage.get(key) for usage in usages]
        # Not isinstance: True is an int too.
        tokens[field] = sum(value for value in values if type(value) is int)
    return {**tokens, "source": source}


def is_test_file(path):
    """A test file by its name or by a folder of its path."""
    *folders, name = path.split("/")
    return bool(TEST_NAME.fullmatch(name)) or any(folder in TEST_FOLDERS for folder in folders)


def quote_path(path):
    """A path for git fast-import: C-style quoted, every unusual byte in octal."""
    quoted = b"".join(
        bytes([byte]) if 0x20 <= byte < 0x7F and byte not in b'"\\' else b"\\%03o" % byte
        for byte in path
    )
    return b'"' + quoted + b'"'


def interrupt(number, _frame):
    # One signal is enough: a second one must not break the clean stop.
    for name in STOP_SIGNALS:
        signal.signal(name, signal.SIG_IGN)
    raise Interrupted(signal.Signals(number).name)


def proxy_host(value):
    """The host of a proxy address, with or without a scheme."""
    try:
        return urlsplit(value if "://" in value else f"http://{value}").hostname or ""
    except ValueError:
        return ""


def is_loopback(host):
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def base_refusal(name, task_branch):
    """Why the value of --base is not a branch the run may start from, or None."""
    if name.startswith("-"):
        return f"{name!r}: a value that starts with '-' is not a branch"
    if re.fullmatch(COMMIT_PATTERN, name):
        return f"{name}: a commit is not accepted, name a branch"
    if (
        not re.fullmatch(BRANCH_PATTERN, name)
        or ".." in name
        or name.endswith((".", ".lock"))
        or name.startswith("refs/")
        or name == "HEAD"
    ):
        return f"{name!r} is not a branch name"
    if name == task_branch:
        return f"{name} is the branch of the task itself"
    return None


def main(arguments):
    if arguments == ["--proxy"]:
        proxy_main()
        return 0
    usage = (
        "Usage: python3 .claude/scripts/runner.py <slug>"
        " [--base <branch>] [--accept-only] [--no-pr]"
    )
    base = None
    accept_only = False
    no_pr = False
    options = arguments[1:]
    while options:
        if options[0] == "--no-pr" and not no_pr:
            no_pr, options = True, options[1:]
        elif options[0] == "--accept-only" and not accept_only:
            accept_only, options = True, options[1:]
        elif options[0] == "--base" and len(options) > 1 and base is None:
            base, options = options[1], options[2:]
        else:
            arguments = []
            break
    if not arguments or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", arguments[0]):
        print(usage, file=sys.stderr)
        return 2
    attempt = rf"attempt/{re.escape(arguments[0])}-[1-9][0-9]*"
    if accept_only and base is not None and not re.fullmatch(attempt, base):
        refusal = (
            "--accept-only takes --base only for an attempt attempt/<slug>-<n> of the task:"
            " the sandbox knows the base"
        )
        print(f"runner: {refusal}\n{usage}", file=sys.stderr)
        return 2
    # Before any git command: a value like "--upload-pack=..." must never reach git.
    refusal = base_refusal(base, f"feature/{arguments[0]}") if base is not None else None
    if refusal:
        print(f"runner: --base {refusal}\n{usage}", file=sys.stderr)
        return 2
    # nohup ignores SIGHUP on purpose: keep that.
    caught = [
        name
        for name in STOP_SIGNALS
        if name != signal.SIGHUP or signal.getsignal(name) != signal.SIG_IGN
    ]
    for name in caught:
        signal.signal(name, interrupt)
    runner = Runner(arguments[0], base, accept_only, no_pr)
    try:
        runner.execute()
    except RunError as error:
        runner.result.update(status=error.status, reason=str(error))
    except Interrupted as error:
        # An interrupted clean-up does not undo a delivered task.
        if runner.result["status"] != "finished":
            runner.result["status"] = "stopped"
        runner.result["reason"] = f"the runner got {error}"
    except Exception as error:  # the calling session waits for the JSON in any case
        traceback.print_exc()
        runner.result["reason"] = f"{type(error).__name__}: {error}"
    try:
        # A stop signal ends the commit of the attempt: its hooks may run long.
        for name in caught:
            signal.signal(name, interrupt)
        runner.save_attempt()
    except Interrupted as error:
        runner.result["notes"].append(f"the attempt is not saved: the runner got {error}")
    except Exception as error:  # the result matters more than the attempt
        runner.result["notes"].append(f"the attempt is not saved: {error}")
    finally:
        # A signal between the attempt and SIG_IGN would end the runner without a
        # result: it waits blocked and is ignored.
        blocked = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        # The run is over: a stop signal must not leave the proxy or its network behind.
        for name in STOP_SIGNALS:
            signal.signal(name, signal.SIG_IGN)
        signal.pthread_sigmask(signal.SIG_SETMASK, blocked)
    try:
        runner.stop_proxy()
    except Exception as error:  # the result matters more than a proxy left behind
        runner.result["notes"].append(f"the proxy is not removed: {error}")
    try:
        runner.release_image()
    except Exception as error:  # the result matters more than a tag left behind
        runner.result["notes"].append(f"the image tag is not removed: {error}")
    try:
        runner.close_inspection()
    except OSError as error:
        runner.result["notes"].append(f"the inspection repository is not removed: {error}")
    try:
        runner.note_tokens()
    except Exception as error:  # the result matters more than the tokens
        runner.result["notes"].append(f"the tokens are not counted: {error}")
    runner.save()
    log(f"{runner.result['status']}: {runner.result['reason'] or runner.branch}")
    return 0 if runner.result["status"] == "finished" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
