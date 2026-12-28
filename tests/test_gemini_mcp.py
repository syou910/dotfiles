import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
CONFIG = SOURCE / "home/dot_gemini/config"


@unittest.skipUnless(shutil.which("chezmoi"), "requires chezmoi")
class GeminiMcpTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.config = self.root / "empty.toml"
        self.config.touch()
        self.home = str(self.root / "user's home $HOME `test` \\ unicode_日本")

    def render(self, path):
        return subprocess.check_output([
            "chezmoi", "--config", str(self.config),
            "--persistent-state", str(self.root / "state.db"),
            "--cache", str(self.root / "cache"),
            "--source", str(SOURCE), "--destination", str(self.root / "dest"),
            "--override-data", json.dumps({"chezmoi": {"os": "linux", "homeDir": self.home}}),
            "execute-template", "--file", str(CONFIG / path),
        ], text=True)

    def run_modifier(self, raw):
        return subprocess.run(
            [sys.executable, "-c", self.render("modify_private_mcp_config.json.tmpl")],
            input=raw, text=True, capture_output=True,
        )

    def test_missing_configuration_and_idempotence(self):
        for raw in ("", " \n", "{}", '{"unrelated": [1, 2]}'):
            with self.subTest(raw=raw):
                result = self.run_modifier(raw)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["mcpServers"]["hadron"], {
                    "command": self.home + "/.local/bin/hadron", "args": ["mcp", "serve"],
                })
                self.assertEqual(self.run_modifier(result.stdout).stdout, result.stdout)

    def test_other_servers_and_hadron_options_survive(self):
        config = {
            "mcpServers": {
                "DaVinci Resolve": {"command": "/Applications/Resolve", "env": {"NAME": "value"}},
                "hadron": {"command": "old", "args": [], "env": {"EXTRA": "keep"}},
            },
            "extra": {"enabled": True},
        }
        result = self.run_modifier(json.dumps(config))
        self.assertEqual(result.returncode, 0, result.stderr)
        updated = json.loads(result.stdout)
        self.assertEqual(updated["extra"], config["extra"])
        self.assertEqual(updated["mcpServers"]["DaVinci Resolve"], config["mcpServers"]["DaVinci Resolve"])
        self.assertEqual(updated["mcpServers"]["hadron"]["env"], {"EXTRA": "keep"})

    def test_unchanged_settings_preserve_formatting(self):
        config = {"extra": True, "mcpServers": {"hadron": {
            "args": ["mcp", "serve"], "command": self.home + "/.local/bin/hadron",
        }}}
        raw = json.dumps(config, ensure_ascii=False, indent="\t") + "\n\n"
        self.assertEqual(self.run_modifier(raw).stdout, raw)

    def test_invalid_settings_produce_no_replacement(self):
        for raw in ("broken-secret-input", "[]", "null", '{"mcpServers": null}',
                    '{"mcpServers": []}', '{"mcpServers": {"hadron": null}}'):
            with self.subTest(raw=raw):
                result = self.run_modifier(raw)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn(raw, result.stderr)

    def test_hook_command_preserves_home_path(self):
        data = json.loads(self.render("plugins/hadron/hooks.json.tmpl"))
        command = data["hadron"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(shlex.split(command), [self.home + "/.local/bin/hadron", "hook", "decide", "--client", "antigravity"])

    def test_chezmoi_cat_executes_modifier_and_preserves_existing_server(self):
        destination = self.root / "dest"
        target = destination / ".gemini/config/mcp_config.json"
        target.parent.mkdir(parents=True)
        existing = {"mcpServers": {"DaVinci Resolve": {"command": "/Applications/Resolve"}}}
        target.write_text(json.dumps(existing))
        command = [
            "chezmoi", "--config", str(self.config),
            "--persistent-state", str(self.root / "state.db"),
            "--cache", str(self.root / "cache"),
            "--source", str(SOURCE), "--destination", str(destination),
            "--override-data", json.dumps({"chezmoi": {"os": "linux", "homeDir": self.home}}),
            "cat", str(target),
        ]
        result = subprocess.check_output(command, text=True)
        data = json.loads(result)
        self.assertEqual(data["mcpServers"]["DaVinci Resolve"], existing["mcpServers"]["DaVinci Resolve"])
        self.assertEqual(data["mcpServers"]["hadron"]["command"], self.home + "/.local/bin/hadron")
        self.assertEqual(json.loads(target.read_text()), existing)


if __name__ == "__main__":
    unittest.main()
