"""Exercise native Zed settings in an empty home and in an existing one."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from test_platforms import TargetState


TARGETS = {".config/zed/settings.json", ".config/zed/keymap.json",
           ".config/zed/tasks.json", ".local/bin/code"}


@unittest.skipUnless(shutil.which("chezmoi") and os.name != "nt", "requires Unix chezmoi")
class ZedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = TargetState(Path(temp.name), "darwin")
        self.dest = self.state.dest
        self.bin = self.dest / ".local/bin"
        self.bin.mkdir(parents=True)
        self.state.env["PATH"] = str(self.bin)
        self.zed = self.dest / ".config/zed"
        self.zed.mkdir(parents=True)

    def apply_twice(self):
        paths = [str(self.dest / path) for path in sorted(TARGETS)]
        self.state.run("diff", "--use-builtin-diff", "--", *paths)
        self.state.run("apply", "--", *paths)
        self.state.run("apply", "--", *paths)
        self.assertEqual(self.state.run("diff", "--use-builtin-diff", "--", *paths), "")

    def read(self, name):
        expr = '{{ include (joinPath .chezmoi.destDir ".config/zed" "' + name + '") | fromJsonc | mustToJson }}'
        return json.loads(self.state.run("execute-template", expr))

    def test_native_defaults_and_shortcuts(self):
        self.assertTrue(TARGETS <= self.state.managed())
        self.apply_twice()
        self.assertTrue(os.access(self.bin / "code", os.X_OK))
        settings = self.read("settings.json")
        self.assertEqual(settings["theme"]["dark"], "Lara Honya Night")
        self.assertEqual(settings["base_keymap"], "VSCode")
        self.assertFalse(any(settings["telemetry"].values()))
        self.assertEqual(set(settings["agent_servers"]), {"github-copilot-cli", "codex-acp"})
        self.assertEqual(settings["git"]["inline_blame"], {"delay_ms": 600, "enabled": True})
        self.assertEqual(settings["languages"]["Ruby"]["language_servers"][0], "ruby-lsp")
        self.assertEqual(settings["file_types"]["JSONC"], ["*.code-workspace"])
        self.assertTrue(settings["jupyter"]["enabled"])
        self.assertEqual(sum(settings["auto_install_extensions"].values()), 9)
        keys = {k: v for group in self.read("keymap.json") for k, v in group["bindings"].items()}
        self.assertEqual(len(keys), 41)
        expected = {
            "cmd-r": "outline::Toggle", "cmd-shift-r": "project_symbols::Toggle",
            "cmd-j": "editor::JoinLines", "cmd-shift-d": "editor::DuplicateLineDown",
            "ctrl-shift-k": "editor::DeleteLine", "ctrl-cmd-g": "editor::SelectAllMatches",
            "cmd-shift-l": "editor::SplitSelectionIntoLines", "cmd-shift-b": "task::Spawn",
            "cmd-alt-shift-d": "debug_panel::ToggleFocus", "cmd-alt-j": "workspace::ToggleBottomDock",
        }
        for chord, action in expected.items():
            self.assertEqual(keys[chord], action)
        for i in range(9):
            self.assertEqual(keys[f"cmd-{i+1}"], ["pane::ActivateItem", i])
        for i in range(3):
            self.assertEqual(keys[f"ctrl-{i+1}"], ["workspace::ActivatePane", i])
        tasks = self.read("tasks.json")
        self.assertEqual(len({t["label"] for t in tasks}), 10)
        self.assertEqual({t["command"] for t in tasks}, {"cargo", "cmake", "ctest", "dart", "flutter", "python3"})
        self.assertTrue(all(t["cwd"] == "$ZED_WORKTREE_ROOT" for t in tasks))

    def test_existing_jsonc_preferences_tasks_and_bindings_survive(self):
        (self.zed / "settings.json").write_text("""// custom settings
{
  "theme": "Local Theme",
  "telemetry": {"metrics": false},
  "agent_servers": {"local": {"type": "registry"}},
  "git": {"inline_blame": {"enabled": false}, "another": true},
  "languages": {"Ruby": {"tab_size": 4}},
  "file_types": {"JSONC": ["*.local-json"]},
  "auto_install_extensions": {"extra": true},
  "buffer_font_size": 12,
}""")
        (self.zed / "keymap.json").write_text('[{"context":"Pane","bindings":{"cmd-1":"old","cmd-u":"local"}},'
                                             '{"bindings":{"cmd-a":"other"}},]')
        (self.zed / "tasks.json").write_text('[{"label":"Local","command":"true"},'
                                            '{"label":"CMake: Build","command":"old","env":{"K":"V"}}]')
        self.apply_twice()
        settings = self.read("settings.json")
        self.assertIn("// custom settings", (self.zed / "settings.json").read_text())
        self.assertEqual(settings["theme"], "Local Theme")
        self.assertEqual(settings["telemetry"], {"metrics": False})
        self.assertEqual(set(settings["agent_servers"]), {"local"})
        self.assertTrue(settings["git"]["another"])
        self.assertTrue(settings["git"]["inline_blame"]["enabled"])
        self.assertEqual(settings["buffer_font_size"], 16)
        self.assertTrue(settings["auto_install_extensions"]["extra"])
        self.assertEqual(settings["languages"]["Ruby"]["tab_size"], 4)
        self.assertEqual(settings["file_types"]["JSONC"], ["*.local-json", "*.code-workspace"])
        keymap = self.read("keymap.json")
        self.assertEqual(len(keymap), 4)
        self.assertEqual(keymap[0]["bindings"]["cmd-u"], "local")
        self.assertEqual(keymap[0]["bindings"]["cmd-1"], ["pane::ActivateItem", 0])
        tasks = self.read("tasks.json")
        self.assertEqual(len(tasks), 11)
        self.assertEqual(tasks[0]["label"], "Local")
        self.assertEqual(tasks[1]["command"], "cmake")
        self.assertEqual(tasks[1]["env"], {"K": "V"})

    def test_foreign_command_or_symlink_is_not_managed(self):
        code = self.bin / "code"
        code.write_text("#!/bin/sh\nexit 7\n")
        code.chmod(0o755)
        self.assertNotIn(".local/bin/code", self.state.managed())
        foreign = self.dest / "other-bin"
        foreign.mkdir()
        code.rename(foreign / "code")
        self.state.env["PATH"] = str(foreign)
        self.assertNotIn(".local/bin/code", self.state.managed())
        self.state.env["PATH"] = str(self.bin)
        code.symlink_to("missing-link-target")
        self.assertNotIn(".local/bin/code", self.state.managed())
        self.assertTrue(code.is_symlink())

    def test_other_platforms_keep_their_own_theme_only(self):
        for os_name in ("linux", "windows"):
            self.state.target_os = os_name
            managed = self.state.managed()
            self.assertFalse(TARGETS & managed)
            self.assertTrue(any(p.endswith("/themes/lara-honya-night.json") for p in managed))
