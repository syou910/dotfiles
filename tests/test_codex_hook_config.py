"""Check migration of existing Codex hooks without losing local settings."""

import copy
import json
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_codex/modify_hooks.json"
merge_hooks = runpy.run_path(str(SCRIPT))["merge_hooks"]
HOME = Path("/Users/test user")
WRAPPER = str(HOME / ".local/bin/codex-rtk-hadron")


def hook(command, **kwargs):
    return dict(type="command", command=command, **kwargs)


class HookConfigTests(unittest.TestCase):
    def merge(self, config):
        with patch("shutil.which", side_effect=lambda name: "/opt/homebrew/bin/" + name):
            return merge_hooks(copy.deepcopy(config), HOME)

    def test_empty_input_creates_a_single_hook_and_is_idempotent(self):
        result = self.merge({})
        entries = result["hooks"]["PreToolUse"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["matcher"], "Bash")
        command = entries[0]["hooks"][0]
        self.assertEqual(command["command"], "'" + WRAPPER + "'")
        self.assertEqual(command["type"], "command")
        self.assertEqual(command["timeout"], 5)
        self.assertEqual(result, self.merge(result))

    def test_existing_hooks_are_preserved_while_known_writers_are_combined(self):
        rex = {"hooks": [hook("rex session-start", timeout=5)]}
        audit = hook("audit --client codex", custom={"enabled": True})
        prompt = {"type": "prompt", "prompt": "review this command"}
        other_matcher = {"matcher": "Read", "hooks": [hook("rtk hook codex")]}
        config = {
            "extra": {"untouched": True},
            "hooks": {
                "SessionStart": [rex],
                "PreToolUse": [
                    {
                        "matcher": "Bash", "other": "keep",
                        "hooks": [audit, hook(f"'{HOME}/.local/bin/hadron' hook decide --client codex"), prompt],
                    },
                    other_matcher,
                    {"matcher": "Bash", "hooks": [hook("rtk hook codex"), hook("/opt/homebrew/bin/rtk hook codex")]},
                    {"matcher": "Bash", "hooks": [hook("hadron hook decide --client codex"),
                                                  hook("/opt/homebrew/bin/hadron hook decide --client codex")]},
                    {"matcher": "Bash", "hooks": [hook("'" + WRAPPER + "'"), hook("telemetry")]},
                ],
                "AfterToolUse": [{"unknown": [1, 2, 3]}],
            },
        }
        result = self.merge(config)
        self.assertEqual(result["extra"], config["extra"])
        self.assertEqual(result["hooks"]["SessionStart"], [rex])
        self.assertEqual(result["hooks"]["AfterToolUse"], config["hooks"]["AfterToolUse"])
        entries = result["hooks"]["PreToolUse"]
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0]["other"], "keep")
        self.assertEqual(entries[0]["hooks"][0], audit)
        self.assertEqual(entries[0]["hooks"][2], prompt)
        self.assertEqual(entries[1], other_matcher)
        self.assertEqual(entries[2]["hooks"], [hook("telemetry")])
        self.assertEqual(result, self.merge(result))

    def test_unknown_commands_and_matchers_are_not_removed(self):
        entries = [
            {"matcher": "Bash", "hooks": [
                hook("rtk hook codex --custom"),
                hook("/another/bin/hadron hook decide --client codex"),
                hook("rtk hook claude"),
                hook("broken 'quote"),
            ]},
            {"matcher": "Bash|Read", "hooks": [hook("rtk hook codex")]},
        ]
        result = self.merge({"hooks": {"PreToolUse": entries}})
        self.assertEqual(result["hooks"]["PreToolUse"][:2], entries)
        self.assertEqual(len(result["hooks"]["PreToolUse"]), 3)

    def test_unknown_metadata_survives_when_duplicate_entry_becomes_empty(self):
        config = {"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [hook("rtk hook codex")]},
            {"matcher": "Bash", "metadata": "keep", "hooks": [hook("rtk hook codex")]},
        ]}}
        result = self.merge(config)
        self.assertEqual(result["hooks"]["PreToolUse"][1], {"matcher": "Bash", "metadata": "keep", "hooks": []})

    def test_invalid_shapes_raise_without_a_replacement(self):
        for config in (
            [],
            {"hooks": []},
            {"hooks": {"PreToolUse": {}}},
            {"hooks": {"PreToolUse": [None]}},
            {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": None}]}},
            {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [None]}]}},
        ):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.merge(config)

    def test_cli_handles_empty_input_and_rejects_broken_json(self):
        good = subprocess.run(["/usr/bin/python3", str(SCRIPT)], input="", text=True, capture_output=True)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(len(json.loads(good.stdout)["hooks"]["PreToolUse"]), 1)
        for source in ("{broken", "null", "[]"):
            bad = subprocess.run(["/usr/bin/python3", str(SCRIPT)], input=source, text=True, capture_output=True)
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(bad.stdout, "")
            self.assertIn("codex hooks:", bad.stderr)

    def test_cli_preserves_bytes_when_hook_configuration_is_already_current(self):
        initial = subprocess.run(["/usr/bin/python3", str(SCRIPT)], input="", text=True, capture_output=True)
        self.assertEqual(initial.returncode, 0, initial.stderr)
        formatted = json.dumps(json.loads(initial.stdout), ensure_ascii=False, indent="\t") + "\n\n"
        result = subprocess.run(["/usr/bin/python3", str(SCRIPT)], input=formatted, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, formatted)


if __name__ == "__main__":
    unittest.main()
