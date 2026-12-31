"""Apply Hadron client settings without installing clients or starting services."""

import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHEZMOI = shutil.which("chezmoi")
SOURCES = (
    "home/.chezmoiignore",
    "home/.chezmoitemplates/codex-settings.toml.tmpl",
    "home/.chezmoitemplates/hadron-jsonc-settings.tmpl",
    "home/dot_codex/private_config.toml.tmpl",
    "home/dot_codex/modify_private_hadron.config.toml",
    "home/dot_codex/modify_hooks.json",
    "home/dot_config/opencode/opencode.jsonc.tmpl",
    "home/dot_config/opencode/tui.json.tmpl",
    "home/dot_gemini/private_settings.json.tmpl",
    "home/dot_gemini/config/modify_private_mcp_config.json.tmpl",
    "home/private_dot_copilot/private_mcp-config.json.tmpl",
)


class State:
    def __init__(self, root, target_os):
        self.root = root
        self.target_os = target_os
        self.source = root / "source"
        self.dest = root / "user's home"
        self.dest.mkdir()
        self.config = root / "chezmoi.toml"
        self.config.write_text("")
        for name in (*SOURCES, ".chezmoiroot"):
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        # None of the clients, Hadron, RTK, or service managers is on PATH.
        bin_dir = root / "bin"
        bin_dir.mkdir()
        (bin_dir / "python3").symlink_to(sys.executable)
        self.env = dict(os.environ, HOME=str(self.dest), USERPROFILE=str(self.dest),
                        PATH=str(bin_dir), XDG_CONFIG_HOME=str(root / "config"),
                        XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"))
        for key in list(self.env):
            if key.startswith("CHEZMOI_"):
                self.env.pop(key)

    def run(self, *args, check=True, input=None):
        result = subprocess.run([
            CHEZMOI, "--source", str(self.source), "--destination", str(self.dest),
            "--config", str(self.config), "--cache", str(self.root / "cache"),
            "--persistent-state", str(self.root / "state.db"),
            "--override-data", json.dumps({"chezmoi": {"os": self.target_os, "homeDir": str(self.dest)}}),
            "--no-tty", "--no-pager", "--color=false", *args,
        ], text=True, capture_output=True, env=self.env, input=input)
        if check and result.returncode:
            raise AssertionError(result.stderr)
        return result

    def write(self, name, content):
        target = self.dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def json(self, name):
        # Let the same native JSONC parser read comments and trailing commas.
        raw = (self.dest / name).read_text()
        return json.loads(self.run("execute-template", input='{{ fromJsonc ' + json.dumps(raw) + ' | toJson }}').stdout)


@unittest.skipUnless(CHEZMOI, "requires chezmoi")
@unittest.skipIf(os.name == "nt", "Unix Hadron clients")
class HadronClientTests(unittest.TestCase):
    @contextlib.contextmanager
    def state(self, target_os):
        with tempfile.TemporaryDirectory(prefix="dotfiles-hadron-") as directory:
            yield State(Path(directory), target_os)

    def hadron_profile(self, daybreak=False, capabilities=""):
        return f'''# >>> hadron-proxy (codex) >>>
# local profile comment
model_provider = "hadron-codex"
model = "keep-local-model"
daybreak = {str(daybreak).lower()}

[model_providers.hadron-codex]
name = "Hadron local proxy"
base_url = "http://127.0.0.1:9876/backend-api/codex"
wire_api = "responses"
requires_openai_auth = true
{capabilities}
[hooks.state."local-hook"]
trusted_hash = "sha256:fixture"
# <<< hadron-proxy (codex) <<<
'''

    def test_existing_hadron_profile_adds_capability_and_keeps_local_settings(self):
        for target_os in ("darwin", "linux"):
            for daybreak in (False, True):
                with self.subTest(os=target_os, daybreak=daybreak), self.state(target_os) as state:
                    capabilities = '''
[model_providers.hadron-codex.capabilities]
external_web_access = false # keep another capability
''' if daybreak else ""
                    original = self.hadron_profile(daybreak, capabilities)
                    state.write(".codex/hadron.config.toml", original)
                    path = state.dest / ".codex/hadron.config.toml"
                    state.run("apply")
                    after = path.read_text()
                    expected = tomllib.loads(original)
                    expected["model_providers"]["hadron-codex"].setdefault(
                        "capabilities", {},
                    )["cyber_access_programs"] = True
                    self.assertEqual(tomllib.loads(after), expected)
                    for line in original.splitlines():
                        self.assertIn(line, after)
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    state.run("apply")
                    self.assertEqual(path.read_text(), after)
                    self.assertEqual(state.run("diff", "--use-builtin-diff").stdout, "")

    def test_hadron_profile_extends_existing_capability_tables_once(self):
        for definition in (
            '[ model_providers."hadron-codex".capabilities ] # custom\nexternal_web_access = false',
            'capabilities = { external_web_access = false } # custom',
            'capabilities = {} # custom',
        ):
            with self.subTest(definition=definition), self.state("linux") as state:
                original = self.hadron_profile(capabilities=definition)
                state.write(".codex/hadron.config.toml", original)
                path = state.dest / ".codex/hadron.config.toml"
                state.run("apply", str(path))
                expected = tomllib.loads(original)
                expected["model_providers"]["hadron-codex"]["capabilities"]["cyber_access_programs"] = True
                self.assertEqual(tomllib.loads(path.read_text()), expected)
                self.assertIn("# custom", path.read_text())
                state.run("verify", str(path))

    def test_hadron_profile_keeps_explicit_capabilities_and_daybreak_changes(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), self.state("darwin") as state:
                original = self.hadron_profile(capabilities=f'''
[model_providers.hadron-codex.capabilities]
cyber_access_programs = {str(enabled).lower()} # local choice
external_web_access = false
''')
                state.write(".codex/hadron.config.toml", original)
                path = state.dest / ".codex/hadron.config.toml"
                state.run("apply")
                self.assertEqual(path.read_text(), original)
                updated = original.replace("daybreak = false", "daybreak = true")
                state.write(".codex/hadron.config.toml", updated)
                state.run("apply")
                self.assertEqual(path.read_text(), updated)

    def test_absent_hadron_profile_is_not_created(self):
        for target_os in ("darwin", "linux", "windows"):
            with self.subTest(os=target_os), self.state(target_os) as state:
                state.run("apply")
                self.assertFalse((state.dest / ".codex/hadron.config.toml").exists())

    def test_linked_hadron_profile_is_not_replaced(self):
        with self.state("darwin") as state:
            original = self.hadron_profile()
            state.write(".codex/local.toml", original)
            path = state.dest / ".codex/hadron.config.toml"
            path.symlink_to("local.toml")
            state.run("apply")
            self.assertTrue(path.is_symlink())
            self.assertEqual(path.read_text(), original)

    def test_inactive_or_unmanaged_hadron_profile_is_unchanged(self):
        generated = self.hadron_profile()
        cases = (
            ("windows", generated),
            ("darwin", generated.replace('model_provider = "hadron-codex"\n', "")),
            ("linux", generated.replace('model_provider = "hadron-codex"', 'model_provider = "local"')),
            ("darwin", generated.replace("# >>> hadron-proxy (codex) >>>\n", "")),
            ("linux", generated.replace("# <<< hadron-proxy (codex) <<<\n", "")),
        )
        for target_os, original in cases:
            with self.subTest(os=target_os, original=original), self.state(target_os) as state:
                state.write(".codex/hadron.config.toml", original)
                state.run("apply")
                self.assertEqual((state.dest / ".codex/hadron.config.toml").read_text(), original)

    def test_new_and_existing_settings_apply_twice_without_duplicate_registration(self):
        for target_os in ("darwin", "linux"):
            for existing in (False, True):
                with self.subTest(os=target_os, existing=existing), self.state(target_os) as state:
                    if existing:
                        state.write(".codex/config.toml", '''# local Codex comment
[mcp_servers.local_hadron]
command = "/previous/bin/hadron"
args = ["mcp", "serve"]
enabled = false
[mcp_servers.local_hadron.env]
CUSTOM = "keep"
[mcp_servers.other]
command = "other"
[hooks.state."local-hook"]
trusted_hash = "sha256:fixture"
''')
                        state.write(".config/opencode/opencode.jsonc", '''{
// local choices
"permission": {"*":"ask","bash":{"git push *":"ask"}},
"provider":{"local":{"name":"keep"}},
"plugin":["hadron-generated.ts"],
"mcp": {"local_hadron":{"type":"local","command":["/old/hadron","mcp","serve"],"enabled":false,"environment":{"CUSTOM":"keep"}},"other":{"type":"remote","url":"https://example.invalid/mcp"}},
}''')
                        state.write(".config/opencode/tui.json", '{"mouse":true,"keybinds":{"editor_open":"alt-e"},"plugin":["custom"]}')
                        for name in (".gemini/settings.json", ".gemini/config/mcp_config.json", ".copilot/mcp-config.json"):
                            state.write(name, json.dumps({"extra": "keep", "mcpServers": {
                                "local_hadron": {"command": "/old/hadron", "args": ["mcp", "serve"],
                                                 "env": {"CUSTOM": "keep"}, "tools": ["read_only"], "disabled": True},
                                "other": {"command": "other"},
                            }}))
                        state.write(".codex/hooks.json", json.dumps({"hooks": {
                            "SessionStart": [{"hooks": [{"type": "command", "command": "rex-start"}]}],
                            "PreToolUse": [{"matcher": "Bash", "hooks": [
                                {"type": "command", "command": "rtk hook codex"},
                                {"type": "command", "command": "audit-local"},
                            ]}],
                        }}))
                    state.run("apply")
                    state.run("verify")
                    self.assertEqual((state.dest / ".copilot").stat().st_mode & 0o777, 0o700)
                    self.assertEqual((state.dest / ".copilot/mcp-config.json").stat().st_mode & 0o777, 0o600)
                    before = {str(p.relative_to(state.dest)): p.read_bytes() for p in state.dest.rglob("*") if p.is_file()}
                    state.run("apply")
                    self.assertEqual(state.run("diff", "--use-builtin-diff").stdout, "")
                    self.assertEqual(before, {str(p.relative_to(state.dest)): p.read_bytes() for p in state.dest.rglob("*") if p.is_file()})
                    codex = tomllib.loads((state.dest / ".codex/config.toml").read_text())
                    name = "local_hadron" if existing else "hadron"
                    self.assertIn(name, codex["mcp_servers"])
                    if existing:
                        self.assertNotIn("hadron", codex["mcp_servers"])
                        self.assertFalse(codex["mcp_servers"][name]["enabled"])
                        self.assertEqual(codex["hooks"]["state"]["local-hook"]["trusted_hash"], "sha256:fixture")
                    for path, key in ((".config/opencode/opencode.jsonc", "mcp"),
                                      (".gemini/settings.json", "mcpServers"),
                                      (".gemini/config/mcp_config.json", "mcpServers"),
                                      (".copilot/mcp-config.json", "mcpServers")):
                        data = state.json(path)
                        self.assertIn(name, data[key], path)
                        if existing:
                            self.assertNotIn("hadron", data[key], path)
                            self.assertIn("other", data[key], path)
                        self.assertEqual(sum(1 for s in data[key].values() if isinstance(s, dict) and
                                             (s.get("args") == ["mcp", "serve"] or isinstance(s.get("command"), list)
                                              and s["command"][-2:] == ["mcp", "serve"])), 1, path)
                    gemini = state.json(".gemini/settings.json")
                    self.assertEqual("davinci_resolve" in gemini["mcpServers"], target_os == "darwin")
                    if existing:
                        opencode = state.json(".config/opencode/opencode.jsonc")
                        self.assertEqual(opencode["permission"], {"*": "ask", "bash": {"git push *": "ask"}})
                        self.assertEqual(opencode["plugin"], ["hadron-generated.ts"])
                        self.assertEqual(opencode["mcp"][name]["environment"], {"CUSTOM": "keep"})
                        self.assertIn("// local choices", (state.dest / ".config/opencode/opencode.jsonc").read_text())
                        tui = state.json(".config/opencode/tui.json")
                        self.assertTrue(tui["mouse"])
                        self.assertEqual(tui["keybinds"]["editor_open"], "alt-e")
                        self.assertEqual(len(tui["plugin"]), 2)
                    if target_os == "darwin":
                        hooks = state.json(".codex/hooks.json")["hooks"]
                        commands = [h["command"] for e in hooks["PreToolUse"] for h in e["hooks"]]
                        self.assertEqual(sum("codex-rtk-hadron" in c for c in commands), 1)
                        if existing:
                            self.assertIn("audit-local", commands)
                            self.assertEqual(hooks["SessionStart"][0]["hooks"][0]["command"], "rex-start")

    def test_restricted_client_permissions_do_not_expand(self):
        with self.state("linux") as state:
            state.write(".copilot/mcp-config.json", '{"mcpServers":{"hadron":{"type":"local","tools":[]}}}')
            (state.dest / ".copilot").chmod(0o700)
            state.write(".config/opencode/opencode.jsonc", '{"permission":{"bash":"deny"}}')
            state.run("apply")
            self.assertEqual((state.dest / ".copilot").stat().st_mode & 0o777, 0o700)
            self.assertEqual(state.json(".copilot/mcp-config.json")["mcpServers"]["hadron"]["tools"], [])
            self.assertEqual(state.json(".config/opencode/opencode.jsonc")["permission"], {"bash": "deny"})
            state.run("verify")

    def test_existing_opencode_without_a_policy_keeps_using_client_defaults(self):
        with self.state("linux") as state:
            state.write(".config/opencode/opencode.jsonc", '{"model":"local"}')
            state.run("apply")
            config = state.json(".config/opencode/opencode.jsonc")
            self.assertNotIn("permission", config)
            self.assertIn("hadron", config["mcp"])
            state.run("verify")

    def test_invalid_jsonc_never_replaces_existing_settings(self):
        for target in (".config/opencode/opencode.jsonc", ".gemini/settings.json", ".copilot/mcp-config.json"):
            for content in ("broken", "[]", '{"mcp":null,"mcpServers":[]}'):
                with self.subTest(target=target, content=content), self.state("darwin") as state:
                    state.write(target, content)
                    result = state.run("cat", str(state.dest / target), check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual((state.dest / target).read_text(), content)

    def test_windows_keeps_local_opencode_settings_without_registering_hadron(self):
        with self.state("windows") as state:
            state.write(".config/opencode/opencode.jsonc", '{"permission":{"*":"deny"},"mcp":{"local":{"type":"remote","url":"https://example.invalid"}},"plugin":["custom"]}')
            state.write(".config/opencode/tui.json", '{"plugin":["custom"],"mouse":true}')
            state.run("apply")
            state.run("apply")
            self.assertEqual(state.run("diff", "--use-builtin-diff").stdout, "")
            config = state.json(".config/opencode/opencode.jsonc")
            self.assertEqual(config["permission"], {"*": "deny"})
            self.assertEqual(config["plugin"], ["custom"])
            self.assertEqual(list(config["mcp"]), ["local"])
            self.assertEqual(state.json(".config/opencode/tui.json")["plugin"], ["custom"])
            self.assertNotIn("hadron", tomllib.loads((state.dest / ".codex/config.toml").read_text()).get("mcp_servers", {}))
            self.assertFalse((state.dest / ".copilot/mcp-config.json").exists())
            self.assertFalse((state.dest / ".gemini/settings.json").exists())

    def test_gemini_existing_resolve_alias_is_not_registered_again(self):
        with self.state("darwin") as state:
            command = "/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Applications/ResolveMCP"
            state.write(".gemini/settings.json", json.dumps({"mcpServers": {"Resolve from app": {"command": command}}}))
            state.run("apply")
            servers = state.json(".gemini/settings.json")["mcpServers"]
            self.assertEqual(sum(s.get("command") == command for s in servers.values()), 1)
            self.assertIn("Resolve from app", servers)


if __name__ == "__main__":
    unittest.main()
