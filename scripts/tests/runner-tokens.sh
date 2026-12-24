#!/bin/bash
# Checks `tokens` of the runner result for every end of the run. Uses the harness of
# scripts/tests/test_runner.py (a fake claude), wrapped by a claude that adds usage to
# the log and to the result event. Kept from the acceptance of runner-usage.
# Usage: bash scripts/tests/runner-tokens.sh
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT" || exit 1
exec python3 -I - "$ROOT" <<'PY'
import importlib.util, json, os, sys, unittest
from pathlib import Path

ROOT = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("test_runner", ROOT / "scripts/tests/test_runner.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)

# Plays claude around the fake of test_runner.py: right after its system/init event,
# assistant events with usage (FAKE_USAGE_EVENTS); each of its result events comes 3
# times, as real claude repeats it, with the same cumulative modelUsage
# (FAKE_MODEL_USAGE) and a smaller main-session "usage"; FAKE_NO_RESULT drops the
# result events; FAKE_HANG_AFTER keeps the agent running after the fake exits.
WRAPPER = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
real = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude-real")
if "-p" not in sys.argv[1:]:
    os.execv(sys.executable, [sys.executable, real, *sys.argv[1:]])
child = subprocess.Popen([sys.executable, real, *sys.argv[1:]], stdout=subprocess.PIPE, text=True)
for line in child.stdout:
    try:
        event = json.loads(line)
    except ValueError:
        event = None
    if isinstance(event, dict) and event.get("type") == "result":
        if os.environ.get("FAKE_NO_RESULT"):
            continue
        if os.environ.get("FAKE_MODEL_USAGE"):
            event["modelUsage"] = json.loads(os.environ["FAKE_MODEL_USAGE"])
            event["usage"] = {"input_tokens": 7, "cache_creation_input_tokens": 70,
                              "cache_read_input_tokens": 700, "output_tokens": 77}
        line = (json.dumps(event) + "\n") * 3
    sys.stdout.write(line)
    sys.stdout.flush()
    if isinstance(event, dict) and event.get("type") == "system" and event.get("subtype") == "init":
        for usage_event in json.loads(os.environ.get("FAKE_USAGE_EVENTS", "[]")):
            print(json.dumps(usage_event), flush=True)
code = child.wait()
if os.environ.get("FAKE_HANG_AFTER"):
    import time
    time.sleep(300)
sys.exit(code)
'''


def usage(i, cw, cr, out):
    return {"input_tokens": i, "cache_creation_input_tokens": cw,
            "cache_read_input_tokens": cr, "output_tokens": out}


def assistant(msg_id, u, parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"id": msg_id, "role": "assistant", "usage": u,
                        "content": [{"type": "text", "text": "..."}]}}


# Message m1 comes in two events (one per content block), as claude streams it: it
# counts once. Message m2 is of a subagent.
EVENTS = [
    assistant("msg_m1", usage(10, 100, 1000, 1)),
    assistant("msg_m1", usage(10, 100, 1000, 1)),
    assistant("msg_m2", usage(5, 50, 500, 2), parent="toolu_task"),
]
FROM_LOG = {"input": 15, "cache_write": 150, "cache_read": 1500, "output": 3, "source": "log"}
MODEL_USAGE = {
    "model-a": {"inputTokens": 20, "cacheCreationInputTokens": 200,
                "cacheReadInputTokens": 2000, "outputTokens": 300, "costUSD": 1.0},
    "model-b": {"inputTokens": 1, "cacheCreationInputTokens": 2,
                "cacheReadInputTokens": 3, "outputTokens": 4, "costUSD": 0.5},
}
FROM_RESULT = {"input": 21, "cache_write": 202, "cache_read": 2003, "output": 304,
               "source": "result"}

LINES = []


class Usage(tr.RunnerTest):
    def setUp(self):
        super().setUp()
        claude = self.bin / "claude"
        claude.rename(self.bin / "claude-real")
        claude.write_text(WRAPPER)
        claude.chmod(0o755)
        self.env.update(FAKE_USAGE_EVENTS=json.dumps(EVENTS),
                        FAKE_MODEL_USAGE=json.dumps(MODEL_USAGE))

    def run(self, result=None):
        mark, text = self.LINE
        outcome = unittest.TestResult()
        super().run(outcome)
        problems = outcome.failures + outcome.errors
        if problems:
            LINES.append(f"FAIL [{mark}] {text}")
            LINES.append("    " + problems[0][1].strip().splitlines()[-1][:400])
        else:
            LINES.append(f"OK [{mark}] {text}")


def case(mark, text):
    def wrap(method):
        cls = type(method.__name__, (Usage,), {"LINE": (mark, text), "runTest": method})
        CASES.append(cls)
        return method
    return wrap


CASES = []


@case("new", "a finished run writes the tokens of all models from the result event")
def finished(self):
    self.make_repo()
    result = self.run_runner("", "finished")
    self.assertEqual(result.get("tokens"), FROM_RESULT)


@case("keep", "a finished run still writes cost_usd and rate_limit")
def cost(self):
    self.make_repo()
    result = self.run_runner("", "finished")
    self.assertEqual(result.get("cost_usd"), 1.5)
    self.assertEqual(result.get("rate_limit"), {"status": "allowed"})


@case("new", "a check-failed run writes the tokens from the result event")
def check_failed(self):
    self.make_repo()
    result = self.run_runner("wrong", "check-failed", "task")
    self.assertEqual(result.get("tokens"), FROM_RESULT)


@case("new", "a stopped run with a result event writes the tokens from it")
def stopped_result(self):
    self.make_repo()
    result = self.run_runner("gives-up", "stopped", "not closed")
    self.assertEqual(result.get("tokens"), FROM_RESULT)


@case("new", "a timeout run writes the tokens summed from the log, a message once")
def timeout(self):
    self.make_repo(timeout="0.05")
    result = self.run_runner("hang", "timeout")
    self.assertEqual(result.get("tokens"), FROM_LOG)


@case("new", "a timeout after a result event writes the tokens from the result event")
def timeout_after_result(self):
    self.make_repo(timeout="0.05")
    result = self.run_runner("gives-up", "timeout", FAKE_HANG_AFTER="1")
    self.assertEqual(result.get("tokens"), FROM_RESULT)


@case("new", "an agent that exits without a result event: tokens summed from the log")
def no_result(self):
    self.make_repo()
    result = self.run_runner("gives-up", "stopped", FAKE_NO_RESULT="1")
    self.assertEqual(result.get("tokens"), FROM_LOG)


@case("new", "result.json in the run folder holds the same tokens as the printed result")
def saved(self):
    self.make_repo(timeout="0.05")
    result = self.run_runner("hang", "timeout")
    saved = json.loads((Path(result["log"]).parent / "result.json").read_text())
    self.assertEqual(saved.get("tokens"), FROM_LOG)


@case("new", "a run stopped before the agent has the field tokens, null")
def no_agent(self):
    self.make_repo(accept=False)
    (self.repo / f".context/tasks/{tr.SLUG}.accept.sh").write_text(tr.ACCEPT_TEXT)
    result = self.finish(self.start(""))
    self.assertEqual(result["status"], "accept-unreviewed")
    self.assertIn("tokens", result)
    self.assertIsNone(result["tokens"])


@case("new", "an --accept-only run has the field tokens, null, not the tokens of the agent run")
def accept_only(self):
    self.make_repo()
    failed = self.fail_by_the_script()
    self.assertEqual(failed.get("tokens"), FROM_RESULT)
    result = self.accept_only()
    self.assertIn("tokens", result)
    self.assertIsNone(result["tokens"])


for cls in CASES:
    cls("runTest").run()
print("\n".join(LINES))
sys.exit(1 if any(line.startswith("FAIL") for line in LINES) else 0)
PY
