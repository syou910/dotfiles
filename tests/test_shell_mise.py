"""Exercise shell startup and mise defaults with isolated homes and fake tools."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

from test_platforms import TargetState

ROOT = Path(__file__).resolve().parents[1]
FISH = shutil.which('fish')
PWSH = os.environ.get('POWERSHELL_TEST_EXE') or shutil.which('pwsh')


class MiseDefaultsTests(unittest.TestCase):
    def test_missing_defaults_preserve_existing_versions_and_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            state = TargetState(Path(directory), 'linux')
            target = state.dest / '.config/mise/config.toml'
            target.parent.mkdir(parents=True)
            target.write_text('[tools]\nnode = "24"\npython = "3.12"\n[settings]\nexperimental = true\n')
            state.run('apply', str(target))
            config = tomllib.loads(target.read_text())
            self.assertEqual(config['tools'], {'node': '24', 'python': '3.12', 'npm:@google/clasp': 'latest'})
            self.assertTrue(config['settings']['experimental'])
            state.run('apply', str(target))
            self.assertEqual(state.run('diff', str(target)), '')

    def test_initial_defaults_and_unchanged_existing_format(self):
        for target_os in ('darwin', 'linux', 'windows'):
            with self.subTest(os=target_os), tempfile.TemporaryDirectory() as directory:
                state = TargetState(Path(directory), target_os)
                target = state.dest / '.config/mise/config.toml'
                self.assertEqual(tomllib.loads(state.cat('.config/mise/config.toml'))['tools'],
                                 {'node': 'lts', 'npm:@google/clasp': 'latest'})
                target.parent.mkdir(parents=True)
                raw = '# local choices\n[tools]\nnode = "22"\n"npm:@google/clasp" = "3.3"\n'
                target.write_text(raw)
                self.assertEqual(state.cat('.config/mise/config.toml'), raw)


@unittest.skipUnless(FISH, 'requires fish')
class FishStartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = TargetState(Path(self.temp.name), 'linux')
        self.bin = self.state.dest / 'bin'
        self.bin.mkdir()
        self.log = self.state.dest / 'activation.log'
        self.rendered = self.state.root / 'config.fish'
        self.rendered.write_text(self.state.cat('.config/fish/config.fish'))
        self.env = dict(self.state.env, PATH=str(self.bin), TERM='dumb', ACTIVATE_LOG=str(self.log))
        for name in ('MISE_SHELL', 'MISE_SHIMS_DIR', 'MISE_DATA_DIR', 'XDG_DATA_HOME',
                     'OPENCODE_CONFIG_CONTENT', 'DOTFILES_CODEX_HADRON_PROXY', 'DOTFILES_OPENCODE_HADRON_PROXY'):
            self.env.pop(name, None)

    def fake(self, name, code):
        path = self.bin / name
        path.write_text('#!' + sys.executable + '\n' + code)
        path.chmod(0o700)

    def run_fish(self, commands):
        result = subprocess.run([FISH, '--no-config', '-i', '-c', commands],
                                env=self.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('Unknown command', result.stderr)
        return result.stdout

    def test_missing_tools_and_repeated_path_setup(self):
        user_bin = self.state.dest / '.local/bin'
        user_bin.mkdir(parents=True)
        script = f'''source '{self.rendered}'; set first $PATH
source '{self.rendered}'; test (string join : $first) = (string join : $PATH); or exit 8
contains -- '{user_bin}' $PATH; or exit 9
set -q OPENCODE_CONFIG_CONTENT; and exit 10
functions -q codex; and exit 11
exit 0'''
        self.run_fish(script)

    def test_activate_once_or_respect_existing_homebrew_activation(self):
        self.fake('mise', 'import os\nfrom pathlib import Path\np=Path(os.environ["ACTIVATE_LOG"])\np.write_text(p.read_text()+"activate\\n" if p.exists() else "activate\\n")\nprint("function __mise_env_eval; end")\n')
        self.run_fish(f"source '{self.rendered}'; source '{self.rendered}'; functions -q __mise_env_eval")
        self.assertEqual(self.log.read_text(), 'activate\n')
        self.log.unlink()
        self.run_fish(f"function __mise_env_eval; end; source '{self.rendered}'; source '{self.rendered}'")
        self.assertFalse(self.log.exists())
        self.env['MISE_FISH_AUTO_ACTIVATE'] = '0'
        self.run_fish(f"source '{self.rendered}'")
        self.assertFalse(self.log.exists())

    def test_available_node_and_clasp_are_discovered_in_existing_shims(self):
        shims = self.state.dest / '.local/share/mise/shims'
        shims.mkdir(parents=True)
        for name in ('node', 'clasp'):
            file = shims / name
            file.write_text('#!' + sys.executable + '\nprint("version-fixture")\n')
            file.chmod(0o700)
        self.run_fish(f"source '{self.rendered}'; node --version; and clasp --version")

    def test_nested_shell_deduplicates_anyenv_and_custom_shims(self):
        shims = self.state.dest / 'custom shims'
        shims.mkdir()
        self.env.update(MISE_SHIMS_DIR=str(shims), PATH=f'{self.bin}:{self.bin}')
        self.fake('anyenv', 'print("set -gx PATH $PATH $HOME/bin")')
        script = f"source '{self.rendered}'; string join : $PATH"
        self.env['PATH'] = self.run_fish(script).strip()
        entries = self.env['PATH'].split(':')
        self.assertEqual(entries[0], str(shims))
        self.assertEqual(entries.count(str(self.bin)), 1)
        self.assertEqual(len(set(entries)), len(entries))
        self.assertEqual(self.run_fish(script).strip(), self.env['PATH'])

    def test_existing_proxy_opt_in_survives_reapply(self):
        config = self.state.dest / '.config/fish/config.fish'
        config.parent.mkdir(parents=True)
        config.write_text("alias codex 'codex --profile hadron'\nset -gx OPENCODE_CONFIG_CONTENT '{\"url\":\"http://127.0.0.1:8768/v1\"}'\n")
        first = self.state.cat('.config/fish/config.fish')
        self.state.run('apply', str(config))
        self.assertEqual(config.read_text(), first)
        second = self.state.cat('.config/fish/config.fish')
        self.assertEqual(first, second)
        self.state.run('apply', str(config))
        self.assertEqual(self.state.run('diff', str(config)), '')
        self.run_fish(f"source '{config}'; functions -q codex; and set -q OPENCODE_CONFIG_CONTENT")
        self.env.update(DOTFILES_CODEX_HADRON_PROXY='0', DOTFILES_OPENCODE_HADRON_PROXY='0')
        self.run_fish(f"source '{config}'; functions -q codex; and exit 12; set -q OPENCODE_CONFIG_CONTENT; and exit 13; exit 0")


@unittest.skipUnless(PWSH and os.name != 'nt', 'requires PowerShell 7 and POSIX executable fixtures')
class PowerShellStartupTests(unittest.TestCase):
    def test_windows_shims_and_overrides_use_one_existing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            env = dict(os.environ, HOME=directory, PATH=directory,
                       PROFILE_UNDER_TEST=str(ROOT / 'home/dot_config/powershell/profile.ps1'))
            paths = {'LOCALAPPDATA': 'mise/shims', 'XDG_DATA_HOME': 'mise/shims',
                     'MISE_DATA_DIR': 'shims', 'MISE_SHIMS_DIR': ''}
            for key in paths:
                env.pop(key, None)
            for key, suffix in paths.items():
                env[key] = str(home / key)
                shims = home / key / suffix
                shims.mkdir(parents=True)
                script = '. $env:PROFILE_UNDER_TEST; . $env:PROFILE_UNDER_TEST; $env:PATH'
                result = subprocess.run([PWSH, '-NoProfile', '-Command', script], env=env,
                                        text=True, capture_output=True, timeout=20, check=True)
                entries = result.stdout.strip().split(os.pathsep)
                self.assertEqual(entries[0], str(shims))
                self.assertEqual([p for p in entries if p.startswith(directory + os.sep)], [str(shims)])
                self.assertEqual(entries.count(str(ROOT / 'home/dot_config/powershell/bin')), 1)

    def test_mise_activation_preserves_hook_and_path_when_profile_is_loaded_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            task_home = Path(directory)
            binary_dir = task_home / 'bin'
            binary_dir.mkdir()
            log = task_home / 'activation.log'
            stub = binary_dir / 'mise'
            stub.write_text('#!' + sys.executable + '\nimport os\nfrom pathlib import Path\np=Path(os.environ["ACTIVATE_LOG"])\np.write_text(p.read_text()+"activate\\n" if p.exists() else "activate\\n")\nprint("function global:_mise_hook {}; function global:prompt { \'mise prompt\' }")\n')
            stub.chmod(0o700)
            env = dict(os.environ, HOME=str(task_home), PATH=str(binary_dir), ACTIVATE_LOG=str(log))
            script = '''. $env:PROFILE_UNDER_TEST
$first = $env:PATH
. $env:PROFILE_UNDER_TEST
if ($first -ne $env:PATH) { exit 8 }
if ((prompt) -ne 'mise prompt') { exit 9 }
if (-not (Get-Command _mise_hook)) { exit 10 }
'''
            env['PROFILE_UNDER_TEST'] = str(ROOT / 'home/dot_config/powershell/profile.ps1')
            result = subprocess.run([PWSH, '-NoLogo', '-NoProfile', '-Command', script], env=env,
                                    text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(log.read_text(), 'activate\n')
            log.unlink()
            result = subprocess.run([PWSH, '-NoLogo', '-NoProfile', '-Command',
                                     "function global:_mise_hook {}; function global:prompt { 'existing prompt' }; . $env:PROFILE_UNDER_TEST; if ((prompt) -ne 'existing prompt') { exit 11 }"],
                                    env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(log.exists())

    def test_missing_tools_do_not_break_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([PWSH, '-NoLogo', '-NoProfile', '-Command',
                                     '. $env:PROFILE_UNDER_TEST; . $env:PROFILE_UNDER_TEST'],
                                    env=dict(os.environ, HOME=directory, PATH=directory,
                                             PROFILE_UNDER_TEST=str(ROOT / 'home/dot_config/powershell/profile.ps1')),
                                    text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('not recognized', result.stderr)


if __name__ == '__main__':
    unittest.main()
