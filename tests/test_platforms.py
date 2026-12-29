"""Check the target state for each OS without applying it to the real home."""

import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHEZMOI = shutil.which("chezmoi")
TERMINAL = "AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState"


def load_jsonc(text):
    # Match JSON strings first so https:// and escaped quotes stay intact.
    token = r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/'
    return json.loads(re.sub(token, lambda m: m[0] if m[0].startswith('"') else " ", text))


class TargetState:
    def __init__(self, root, target_os):
        self.root = root
        self.target_os = target_os
        self.dest = root / "home with spaces"
        self.dest.mkdir()
        self.config = root / "chezmoi.toml"
        self.config.write_text("", encoding="utf-8")
        self.env = dict(os.environ)
        for key in ("CHEZMOI_SOURCE_DIR", "CHEZMOI_CONFIG", "CHEZMOI_DEST_DIR", "CHEZMOI_WORKING_TREE"):
            self.env.pop(key, None)
        self.env.update({
            "HOME": str(self.dest),
            "USERPROFILE": str(self.dest),
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_DATA_HOME": str(root / "data"),
            "XDG_CACHE_HOME": str(root / "cache"),
        })

    def run(self, *args, input=None, home_dir=None):
        data = {"chezmoi": {"os": self.target_os, "homeDir": home_dir or str(self.dest)}}
        command = [
            CHEZMOI,
            "--config", str(self.config),
            "--persistent-state", str(self.root / "state.boltdb"),
            "--cache", str(self.root / "cache"),
            "--source", str(ROOT),
            "--destination", str(self.dest),
            "--override-data", json.dumps(data),
            "--no-tty", "--no-pager", "--color=false",
            *args,
        ]
        result = subprocess.run(command, input=input, text=True, capture_output=True, env=self.env)
        if result.returncode:
            raise AssertionError(f"chezmoi {' '.join(args)} failed ({result.returncode})\n{result.stderr}")
        return result.stdout

    def managed(self):
        return {line.replace("\\", "/") for line in self.run("managed").splitlines()}

    def cat(self, path):
        return self.run("cat", str(self.dest / path))

    def render_template(self, source, home_dir):
        return self.run("execute-template", input=(ROOT / source).read_text(encoding="utf-8"), home_dir=home_dir)


@unittest.skipUnless(CHEZMOI, "requires chezmoi")
class PlatformTests(unittest.TestCase):
    @contextlib.contextmanager
    def state(self, target_os):
        with tempfile.TemporaryDirectory(prefix="dotfiles-platform-") as directory:
            yield TargetState(Path(directory), target_os)

    def test_platform_specific_targets(self):
        shared = {".codex/config.toml", ".codex/AGENTS.md", ".gitconfig", ".ssh/config",
                  ".config/mise/config.toml"}
        mac_only = {
            ".codex/hooks.json",
            ".local/bin/codex-rtk-hadron",
            ".config/rex/init.lua",
            ".config/fish/functions/pyannote-audio.fish",
            ".config/zed/settings.json",
            ".config/zed/keymap.json",
            ".config/zed/tasks.json",
        }
        unix_only = {
            ".local/bin/hadron-ticketed",
            ".codex/local-marketplaces/external-agents",
            ".gemini/config/mcp_config.json",
            ".gemini/config/plugins/hadron/hooks.json",
            ".gemini/settings.json",
            ".copilot/mcp-config.json",
        }
        windows_only = {
            "Documents/PowerShell/Microsoft.PowerShell_profile.ps1",
            ".config/powershell/profile.ps1",
            ".config/powershell/bin/ghro.ps1",
            ".config/powershell/WindowsPreferences.psm1",
            ".config/powershell/windows-preferences.ps1",
            ".config/powershell/windows-preferences.psd1",
            "AppData/Roaming/GitHub CLI/config.yml",
            "AutoHotKey/mackeybind.ahk",
        }
        for target_os in ("darwin", "linux", "windows"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                managed = state.managed()
                self.assertTrue(shared <= managed, shared - managed)
                self.assertNotIn(".codex/rules/default.rules", managed)
                self.assertNotIn(".config/ghro/token", managed)
                for paths, included in ((mac_only, target_os == "darwin"),
                                        (unix_only, target_os != "windows"),
                                        (windows_only, target_os == "windows")):
                    for path in paths:
                        self.assertEqual(path in managed, included, f"{target_os}: {path}")
                if target_os != "windows":
                    # Ignoring only Documents/PowerShell still manages Documents itself.
                    # That changes the existing macOS directory from mode 0700 to 0755.
                    self.assertFalse(any(p == "Documents" or p.startswith("Documents/") for p in managed))
                    documents = state.dest / "Documents"
                    documents.mkdir(mode=0o700)
                    diff = state.run("diff", "--use-builtin-diff")
                    self.assertNotIn("diff --git a/Documents b/Documents", diff)
                    if os.name != "nt":
                        self.assertEqual(documents.stat().st_mode & 0o777, 0o700)
                else:
                    self.assertNotIn(".local/bin/ghro", managed)
                    self.assertNotIn(".config/fish/config.fish", managed)
                    self.assertNotIn(".config/hadron/config.toml", managed)

    def test_windows_optional_directories(self):
        with self.state("windows") as state:
            profile = "OneDrive/Documents/PowerShell/Microsoft.PowerShell_profile.ps1"
            settings = f"{TERMINAL}/settings.json"
            self.assertNotIn(profile, state.managed())
            self.assertNotIn(settings, state.managed())
            (state.dest / "OneDrive/Documents").mkdir(parents=True)
            (state.dest / TERMINAL).mkdir(parents=True)
            managed = state.managed()
            self.assertIn(profile, managed)
            self.assertIn(settings, managed)
            self.assertIn("Documents/PowerShell/Microsoft.PowerShell_profile.ps1", managed)

    def test_rendered_configuration_syntax_and_os_paths(self):
        for target_os in ("darwin", "linux", "windows"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                config = state.cat(".codex/config.toml")
                parsed = tomllib.loads(config)
                self.assertEqual(parsed["model"], "gpt-6-astra" if target_os == "darwin" else "gpt-6.1-sol")
                self.assertEqual(parsed["approvals_reviewer"], "auto_review")
                json_paths = [".config/opencode/opencode.jsonc", ".config/opencode/tui.json",
                              ".gemini/antigravity-cli/settings.json"]
                if target_os != "windows":
                    json_paths += [".gemini/config/mcp_config.json", ".gemini/config/plugins/hadron/hooks.json",
                                   ".gemini/settings.json", ".copilot/mcp-config.json"]
                rendered = [config, state.cat(".codex/AGENTS.md"), state.cat(".gitconfig"), state.cat(".ssh/config")]
                for path in json_paths:
                    text = state.cat(path)
                    self.assertIsInstance(load_jsonc(text), dict, path)
                    rendered.append(text)
                for path in sorted(state.managed()):
                    if path.startswith(".codex/agents/") and path.endswith(".toml"):
                        tomllib.loads(state.cat(path))
                if target_os != "darwin":
                    if target_os == "linux":
                        fish = state.cat(".config/fish/config.fish")
                        self.assertNotIn("--apple-use-keychain", fish)
                        rendered.append(fish)
                    for text in rendered:
                        self.assertNotIn("/Users/kubo", text)
                        self.assertNotIn("/opt/homebrew", text)
                        self.assertNotIn("/Applications/DaVinci Resolve", text)
                opencode = load_jsonc(state.cat(".config/opencode/opencode.jsonc"))
                tui = load_jsonc(state.cat(".config/opencode/tui.json"))
                self.assertEqual("hadron" in opencode.get("mcp", {}), target_os != "windows")
                self.assertEqual("plugin" in tui, target_os != "windows")
                self.assertEqual("親は Astra" in rendered[1], target_os == "darwin")

    @unittest.skipIf(os.name == "nt", "use tests/windows-smoke.ps1 on Windows")
    def test_unix_apply_is_idempotent_and_keeps_machine_state(self):
        for target_os in ("darwin", "linux"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                documents = state.dest / "Documents"
                documents.mkdir(mode=0o700)
                codex = state.dest / ".codex/config.toml"
                codex.parent.mkdir()
                codex.write_text(
                    'model = "previous"\n[projects."/example"]\ntrust_level = "untrusted"\n'
                    '[mcp_servers.node_repl]\ncommand = "app-managed"\n'
                    '[plugins."local@custom"]\nenabled = true\n', encoding="utf-8"
                )
                agy = state.dest / ".gemini/antigravity-cli/settings.json"
                agy.parent.mkdir(parents=True)
                self.assertEqual(json.loads(state.cat(".gemini/antigravity-cli/settings.json"))["trustedWorkspaces"], [])
                agy.write_text('{"trustedWorkspaces":["/example"],"model":"local"}', encoding="utf-8")
                state.run("diff", "--use-builtin-diff")
                state.run("apply")
                state.run("verify")
                state.run("apply")
                self.assertEqual(state.run("diff", "--use-builtin-diff"), "")
                self.assertEqual(documents.stat().st_mode & 0o777, 0o700)
                self.assertEqual(os.readlink(state.dest / ".local/bin/hadron-ticketed"), "hadron")
                config = tomllib.loads(codex.read_text())
                self.assertEqual(config["projects"]["/example"]["trust_level"], "untrusted")
                self.assertEqual(config["mcp_servers"]["node_repl"]["command"], "app-managed")
                self.assertTrue(config["plugins"]["local@custom"]["enabled"])
                settings = json.loads(agy.read_text())
                self.assertEqual(settings["trustedWorkspaces"], ["/example"])
                self.assertEqual(settings["model"], "local")

    def test_rejects_invalid_local_codex_configuration(self):
        with self.state("darwin") as state:
            config = state.dest / ".codex/config.toml"
            config.parent.mkdir()
            config.write_text("[broken", encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, "error calling fromToml"):
                state.cat(".codex/config.toml")
            self.assertEqual(config.read_text(), "[broken")

    def test_windows_home_with_backslashes(self):
        with self.state("windows") as state:
            windows_home = r"C:\Users\Sample User"
            codex = state.render_template("home/dot_codex/private_config.toml.tmpl", windows_home)
            self.assertEqual(tomllib.loads(codex)["model"], "gpt-6.1-sol")
            for source in ("home/dot_config/opencode/opencode.jsonc.tmpl",
                           "home/dot_config/opencode/tui.json.tmpl",
                           "home/dot_gemini/antigravity-cli/private_settings.json.tmpl"):
                load_jsonc(state.render_template(source, windows_home))

    def test_git_and_ssh_os_settings(self):
        for target_os in ("darwin", "linux", "windows"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                git_config = state.cat(".gitconfig")
                ssh_config = state.cat(".ssh/config")
                helper = re.search(r"(?m)^\s*helper\s*=\s*(\S+)", git_config)
                self.assertEqual(helper[1] if helper else None,
                                 {"darwin": "osxkeychain", "windows": "manager", "linux": None}[target_os])
                self.assertEqual(bool(re.search(r"(?m)^\s*autocrlf\s*=\s*false\s*$", git_config)), target_os == "windows")
                self.assertIn("Include config.local", ssh_config)
                self.assertIn("IdentityFile ~/.ssh/github", ssh_config)
                self.assertEqual("UseKeychain yes" in ssh_config, target_os == "darwin")
                self.assertEqual("AddKeysToAgent yes" in ssh_config, target_os != "windows")

    def test_hook_trust_stays_with_destination(self):
        for target_os in ("darwin", "linux", "windows"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                self.assertFalse(tomllib.loads(state.cat(".codex/config.toml")).get("hooks", {}).get("state"))
                config_path = state.dest / ".codex/config.toml"
                config_path.parent.mkdir()
                expected = {"state": {"test-hook:pre_tool_use:0:0": {"trusted_hash": "sha256:isolated-test"}}}
                config_path.write_text('[hooks.state."test-hook:pre_tool_use:0:0"]\n'
                                       'trusted_hash = "sha256:isolated-test"\n', encoding="utf-8")
                before = config_path.read_bytes()
                first = tomllib.loads(state.cat(".codex/config.toml"))
                second = tomllib.loads(state.cat(".codex/config.toml"))
                self.assertEqual(first.get("hooks"), expected)
                self.assertEqual(first, second)
                self.assertEqual(config_path.read_bytes(), before)

    def test_antigravity_mcp_preserves_other_servers(self):
        for target_os in ("darwin", "linux"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                path = state.dest / ".gemini/config/mcp_config.json"
                path.parent.mkdir(parents=True)
                original = {"mcpServers": {"machine-local": {"command": "local-only", "args": ["--keep"]},
                                            "hadron": {"env": {"LOCAL_TEST_SETTING": "kept"}}},
                            "machine-setting": True}
                path.write_text(json.dumps(original), encoding="utf-8")
                merged_text = state.cat(".gemini/config/mcp_config.json")
                merged = json.loads(merged_text)
                self.assertEqual(merged["mcpServers"]["machine-local"], original["mcpServers"]["machine-local"])
                self.assertTrue(merged["machine-setting"])
                self.assertEqual(merged["mcpServers"]["hadron"]["env"], {"LOCAL_TEST_SETTING": "kept"})
                self.assertEqual(merged["mcpServers"]["hadron"]["command"], str(state.dest) + "/.local/bin/hadron")
                self.assertEqual(merged["mcpServers"]["hadron"]["args"], ["mcp", "serve"])
                self.assertEqual(json.loads(path.read_text()), original)
                path.write_text(merged_text, encoding="utf-8")
                self.assertEqual(state.cat(".gemini/config/mcp_config.json"), merged_text)


if __name__ == "__main__":
    unittest.main()
