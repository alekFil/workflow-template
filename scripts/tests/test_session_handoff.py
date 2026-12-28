"""Checks the SessionStart handoff hook (.claude/scripts/session-handoff.py) and the
settings that call it.

Usage: python3 scripts/tests/test_session_handoff.py
"""

import filecmp
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOOK = ROOT / ".claude/scripts/session-handoff.py"
TEMPLATE_HOOK = ROOT / "template/.claude/scripts/session-handoff.py"
SETTINGS = ROOT / ".claude/settings.json"
WORKFLOW = ROOT / "template/WORKFLOW.md"
UNINSTALL = ROOT / "scripts/uninstall.sh"


def settings_result(path, *args):
    return subprocess.run(
        [sys.executable, str(HOOK), "--settings", str(path), *args], capture_output=True, text=True
    )


def run_settings(path, *args):
    return settings_result(path, *args).returncode


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.tmp.name)
        (self.project / ".context/notes").mkdir(parents=True)
        (self.project / "CLAUDE.md").write_text("# demo\n\n- Communication: Russian\n- Context files: Russian\n")

    def tearDown(self):
        self.tmp.cleanup()

    def handoff(self, text):
        (self.project / ".context/notes/handoff.md").write_text(text, encoding="utf-8")

    def run_hook(self, source="compact", env_dir=True, stdin=None, cwd=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if env_dir:
            env["CLAUDE_PROJECT_DIR"] = str(self.project)
        if stdin is None:
            stdin = json.dumps({"hook_event_name": "SessionStart", "source": source})
        result = subprocess.run(
            [sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True, env=env, cwd=cwd
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def context(self, **kwargs):
        output = json.loads(self.run_hook(**kwargs))
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "SessionStart")
        return output["hookSpecificOutput"]["additionalContext"]

    def test_compact_and_clear(self):
        self.handoff("Пакет: задачи a, b.\nMR !12 открыт.\n")
        for source in ("compact", "clear"):
            text = self.context(source=source)
            lines = text.splitlines()
            self.assertEqual(lines[0], "- Communication: Russian")
            self.assertEqual(lines[1:], ["Пакет: задачи a, b.", "MR !12 открыт."])

    def test_startup_and_resume_print_nothing(self):
        self.handoff("secret handoff")
        for source in ("startup", "resume", None):
            self.assertEqual(self.run_hook(source=source), "")

    def test_no_handoff_prints_nothing(self):
        self.assertEqual(self.run_hook(), "")
        self.handoff("  \n")
        self.assertEqual(self.run_hook(), "")

    def test_without_language_line(self):
        (self.project / "CLAUDE.md").write_text("# demo\n")
        self.handoff("state")
        self.assertEqual(self.context(), "state")
        (self.project / "CLAUDE.md").unlink()
        self.assertEqual(self.context(), "state")

    def test_long_handoff_is_cut(self):
        self.handoff("ж" * 30_000)
        text = self.context()
        self.assertLessEqual(len(text), 10_000)
        self.assertTrue(text.startswith("- Communication: Russian\nжжж"))
        # The session learns that the file is cut and how to repair it.
        self.assertIn("handoff truncated", text)
        self.assertIn('rewrite it as the current state only, by /lead, section "Handoff"', text)
        self.assertTrue(text.endswith("]"))
        self.handoff("x" * (10_000 - len("- Communication: Russian\n")))
        text = self.context()
        self.assertEqual(len(text), 10_000)
        self.assertNotIn("handoff truncated", text)

    def test_bad_input_exits_zero(self):
        self.handoff("state")
        for stdin in ("", "not json", "[1, 2]", '{"source": 5}'):
            self.assertEqual(self.run_hook(stdin=stdin), "")

    def test_unreadable_handoff(self):
        (self.project / ".context/notes/handoff.md").mkdir()
        self.assertEqual(self.run_hook(), "")

    def test_project_from_env_not_cwd(self):
        self.handoff("from env")
        with tempfile.TemporaryDirectory() as other:
            self.assertTrue(self.context(cwd=other).endswith("from env"))
        # Without the variable: the cwd of the event.
        self.assertTrue(self.context(env_dir=False, stdin=json.dumps(
            {"source": "clear", "cwd": str(self.project)})).endswith("from env"))


class SettingsTest(unittest.TestCase):
    def test_layers_hold_the_same_hook(self):
        self.assertTrue(filecmp.cmp(HOOK, TEMPLATE_HOOK, shallow=False))
        self.assertTrue(os.access(TEMPLATE_HOOK, os.X_OK))

    def test_root_settings_are_generated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / ".claude/settings.json"
            self.assertEqual(run_settings(path), 0)
            self.assertEqual(path.read_text(), SETTINGS.read_text())

    def test_workflow_sample(self):
        """The sample of WORKFLOW.md, "Handoff after compaction", is the root file."""
        section = WORKFLOW.read_text().split("### Handoff after compaction", 1)[1]
        sample = re.search(r"```json\n(.*?)```", section, re.S).group(1)
        self.assertEqual(json.loads(sample), json.loads(SETTINGS.read_text()))

    def test_root_settings(self):
        data = json.loads(SETTINGS.read_text())
        self.assertEqual(data["autoCompactWindow"], 400_000)
        [entry] = data["hooks"]["SessionStart"]
        self.assertEqual(entry["matcher"], "compact|clear")
        [hook] = entry["hooks"]
        self.assertEqual(hook["type"], "command")
        self.assertIn("$CLAUDE_PROJECT_DIR/.claude/scripts/session-handoff.py", hook["command"])

    def test_command_runs_the_hook(self):
        command = json.loads(SETTINGS.read_text())["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as tmp:
            project = pathlib.Path(tmp)
            env = dict(os.environ, CLAUDE_PROJECT_DIR=str(project))
            event = json.dumps({"source": "clear"})
            # Without the script (after uninstall.sh): silent, exit 0.
            result = subprocess.run(["sh", "-c", command], input=event, capture_output=True, text=True, env=env)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
            (project / ".claude/scripts").mkdir(parents=True)
            (project / ".claude/scripts/session-handoff.py").write_bytes(HOOK.read_bytes())
            (project / ".context/notes").mkdir(parents=True)
            (project / ".context/notes/handoff.md").write_text("state")
            result = subprocess.run(["sh", "-c", command], input=event, capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"], "state")

    def test_command_kept_from_acceptance(self):
        """Kept from the acceptance of lead-handoff-hook: the command of settings.json in a
        project path with a space, run from a subfolder, keeps the handoff verbatim."""
        command = json.loads(SETTINGS.read_text())["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as tmp:
            project = pathlib.Path(tmp) / "my project"
            (project / ".claude/scripts").mkdir(parents=True)
            (project / ".claude/scripts/session-handoff.py").write_bytes(HOOK.read_bytes())
            (project / ".context/notes").mkdir(parents=True)
            (project / "sub").mkdir()
            (project / "CLAUDE.md").write_text("- Communication: Russian\n")
            text = 'Решение: «да» "q" \\ \tпакет'
            (project / ".context/notes/handoff.md").write_text(text, encoding="utf-8")
            env = dict(os.environ, CLAUDE_PROJECT_DIR=str(project))
            result = subprocess.run(["sh", "-c", command], input=json.dumps({"source": "compact"}),
                                    capture_output=True, text=True, env=env, cwd=project / "sub")
            self.assertEqual(result.returncode, 0)
            context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(context, "- Communication: Russian\n" + text)


class InstallSettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / "settings.json"
        self.root = json.loads(SETTINGS.read_text())

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        self.path.write_text(data if isinstance(data, str) else json.dumps(data))

    def data(self):
        return json.loads(self.path.read_text())

    def test_new_file_hides_commits(self):
        self.assertEqual(run_settings(self.path, "--hide-commits"), 0)
        data = self.data()
        self.assertEqual(data.pop("attribution"), {"commit": "", "pr": ""})
        self.assertEqual(data, self.root)

    def test_existing_keys_stay(self):
        self.write({"model": "opus", "autoCompactWindow": 200000, "hooks": {"Stop": []}})
        self.assertEqual(run_settings(self.path, "--hide-commits"), 0)
        data = self.data()
        self.assertNotIn("attribution", data)
        self.assertEqual(data["model"], "opus")
        self.assertEqual(data["autoCompactWindow"], 200000)
        self.assertEqual(data["hooks"]["Stop"], [])
        self.assertEqual(data["hooks"]["SessionStart"], self.root["hooks"]["SessionStart"])

    def test_second_run_changes_nothing(self):
        self.write('{"model":"opus"}')
        self.assertEqual(run_settings(self.path), 0)
        first = self.path.read_text()
        self.assertEqual(run_settings(self.path), 0)
        self.assertEqual(self.path.read_text(), first)
        self.assertEqual(len(self.data()["hooks"]["SessionStart"]), 1)

    def test_complete_file_is_not_rewritten(self):
        text = json.dumps(self.root)  # one line: a rewrite would indent it
        self.write(text)
        self.assertEqual(run_settings(self.path), 0)
        self.assertEqual(self.path.read_text(), text)

    def test_hook_found_by_script_path(self):
        old = {"matcher": "compact", "hooks": [{"type": "command", "command": "python3 .claude/scripts/session-handoff.py"}]}
        self.write({"hooks": {"SessionStart": [old]}})
        self.assertEqual(run_settings(self.path), 0)
        self.assertEqual(self.data()["hooks"]["SessionStart"], [old])

    def test_prints_what_it_added(self):
        cases = [
            (None, ["hook", "autoCompactWindow"]),
            ({"model": "opus"}, ["hook", "autoCompactWindow"]),
            ({"autoCompactWindow": 200000}, ["hook"]),
            ({"hooks": self.root["hooks"]}, ["autoCompactWindow"]),
            (self.root, []),
        ]
        for data, expected in cases:
            self.path.unlink(missing_ok=True)
            if data is not None:
                self.write(data)
            result = settings_result(self.path)
            self.assertEqual(result.returncode, 0, data)
            self.assertEqual(result.stdout.split(), expected, data)

    def test_unexpected_shape_changes_nothing(self):
        for text in ("{ broken", "null", "[]", '{"hooks": []}', '{"hooks": {"SessionStart": {}}}'):
            self.write(text)
            result = settings_result(self.path)
            self.assertEqual(result.returncode, 1, text)
            self.assertEqual(result.stdout, "", text)
            self.assertEqual(self.path.read_text(), text)
            self.assertFalse(self.path.with_name("settings.json.tmp").exists())

    def test_uninstall_knows_the_hook(self):
        """uninstall.sh carries its own copy of the script path and the threshold."""
        spec = importlib.util.spec_from_file_location("handoff", HOOK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text = UNINSTALL.read_text()
        self.assertIn(f'SCRIPT = "{module.SCRIPT}"', text)
        self.assertIn(f"COMPACT_WINDOW = {module.COMPACT_WINDOW:_}", text)
        self.assertIn(module.SCRIPT, module.HOOK_ENTRY["hooks"][0]["command"])

    def test_usage(self):
        result = subprocess.run([sys.executable, str(HOOK), "--bogus"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
