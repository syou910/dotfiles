"""Exercise the PowerShell wrapper with a Python child, never the real gh."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "home/dot_config/powershell/bin/ghro.ps1"
PROFILE = ROOT / "home/dot_config/powershell/profile.ps1"
PWSH = os.environ.get("POWERSHELL_TEST_EXE") or shutil.which("pwsh")
TOKEN = "fixture-read-only-token"
STUB = r"""
import json, os, sys
data = {
    "arguments": sys.argv[1:],
    "stdin": sys.stdin.read(),
    "environment": {key: os.environ.get(key) for key in (
        "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN",
        "GITHUB_ENTERPRISE_TOKEN", "GH_CONFIG_DIR", "GH_PROMPT_DISABLED", "GH_HOST"
    )},
}
print(json.dumps(data, ensure_ascii=False))
sys.stderr.write("child stderr\n")
sys.exit(23)
"""
RUNNER = r"""
Set-Variable -Name HOME -Value $env:GHRO_TEST_HOME -Scope Global -Force
function global:Get-Command {
    if ($env:GHRO_TEST_NO_EXECUTABLE -eq '1') { return $null }
    [PSCustomObject]@{ Source = $env:GHRO_TEST_EXECUTABLE }
}
$forwarded = @('-c', $env:GHRO_TEST_STUB) + @(
    ConvertFrom-Json $env:GHRO_TEST_ARGUMENTS
)
if ($env:GHRO_TEST_CAPTURE -eq 'merge') {
    $captured = & $env:GHRO_TEST_SCRIPT @forwarded 2>&1
    $code = $LASTEXITCODE
    $captured | ForEach-Object { $_.ToString() }
} elseif ($env:GHRO_TEST_CAPTURE -eq 'assignment') {
    $captured = & $env:GHRO_TEST_SCRIPT @forwarded
    $code = $LASTEXITCODE
    $captured | ConvertFrom-Json | ConvertTo-Json -Compress
} elseif ($env:GHRO_TEST_CAPTURE -eq 'pipeline') {
    & $env:GHRO_TEST_SCRIPT @forwarded | ConvertFrom-Json | ConvertTo-Json -Compress
    $code = $LASTEXITCODE
} elseif ($env:GHRO_TEST_PIPELINE -eq '1') {
    @('first line', '日本語') | & $env:GHRO_TEST_SCRIPT @forwarded
    $code = $LASTEXITCODE
} else {
    & $env:GHRO_TEST_SCRIPT @forwarded
    $code = $LASTEXITCODE
}
@{
    GH_TOKEN = $env:GH_TOKEN
    GITHUB_TOKEN = $env:GITHUB_TOKEN
    GH_ENTERPRISE_TOKEN = $env:GH_ENTERPRISE_TOKEN
    GITHUB_ENTERPRISE_TOKEN = $env:GITHUB_ENTERPRISE_TOKEN
    GH_CONFIG_DIR = $env:GH_CONFIG_DIR
    GH_HOST = $env:GH_HOST
} | ConvertTo-Json | Set-Content -LiteralPath $env:GHRO_TEST_PARENT_STATE
exit $code
"""


@unittest.skipUnless(PWSH, "requires PowerShell 7 (or POWERSHELL_TEST_EXE)")
class WindowsGhroTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home with spaces"
        self.config = self.home / ".config/ghro"
        self.config.mkdir(parents=True)
        self.token_file = self.config / "token"
        self.token_file.write_text(TOKEN + "\n", encoding="utf-8")
        self.parent_state = Path(self.temp.name) / "parent.json"
        self.parent_env = {
            "GH_TOKEN": "fixture-parent-gh-token",
            "GITHUB_TOKEN": "fixture-parent-github-token",
            "GH_ENTERPRISE_TOKEN": "fixture-parent-enterprise-token",
            "GITHUB_ENTERPRISE_TOKEN": "fixture-parent-github-enterprise-token",
            "GH_CONFIG_DIR": "fixture-parent-config",
            "GH_HOST": "fixture-enterprise.example",
        }

    def invoke(self, arguments=None, stdin="", pipeline=False, no_executable=False, capture=""):
        env = dict(os.environ, **self.parent_env)
        env.update({
            "GHRO_TEST_HOME": str(self.home),
            "GHRO_TEST_EXECUTABLE": sys.executable,
            "GHRO_TEST_SCRIPT": str(SCRIPT),
            "GHRO_TEST_STUB": STUB,
            "GHRO_TEST_ARGUMENTS": json.dumps(arguments or []),
            "GHRO_TEST_PARENT_STATE": str(self.parent_state),
            "GHRO_TEST_PIPELINE": "1" if pipeline else "0",
            "GHRO_TEST_NO_EXECUTABLE": "1" if no_executable else "0",
            "GHRO_TEST_CAPTURE": capture,
            "PYTHONIOENCODING": "utf-8",
        })
        return subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-Command", RUNNER],
            input=stdin, text=True, encoding="utf-8", capture_output=True,
            env=env, timeout=20,
        )

    def assert_parent_unchanged(self):
        self.assertEqual(json.loads(self.parent_state.read_text()), self.parent_env)

    def test_arguments_streams_exit_and_child_only_credentials(self):
        arguments = ["api", "--jq", '.items[] | "日本語"', "", "a b", 'a"b', "$(literal)"]
        result = self.invoke(arguments, stdin="raw stdin\n日本語\n")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertIn("child stderr", result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["arguments"], arguments)
        self.assertEqual(output["stdin"], "raw stdin\n日本語\n")
        self.assertEqual(output["environment"], {
            "GH_TOKEN": TOKEN,
            "GITHUB_TOKEN": None,
            "GH_ENTERPRISE_TOKEN": None,
            "GITHUB_ENTERPRISE_TOKEN": None,
            "GH_CONFIG_DIR": str(self.config),
            "GH_PROMPT_DISABLED": "1",
            "GH_HOST": "github.com",
        })
        self.assert_parent_unchanged()

    def test_powershell_pipeline_input_is_forwarded(self):
        result = self.invoke(pipeline=True)
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout)["stdin"].splitlines(), ["first line", "日本語"])
        self.assert_parent_unchanged()

    def test_powershell_stderr_can_be_redirected(self):
        result = self.invoke(capture="merge")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("child stderr", result.stdout.splitlines())
        self.assert_parent_unchanged()

    def test_stdout_can_be_captured_and_parsed_in_powershell(self):
        for capture in ["assignment", "pipeline"]:
            with self.subTest(capture=capture):
                result = self.invoke(["api", "user"], capture=capture)
                self.assertEqual(result.returncode, 23, result.stderr)
                output = json.loads(result.stdout)
                self.assertEqual(output["arguments"], ["api", "user"])
                self.assertEqual(output["environment"]["GH_TOKEN"], TOKEN)
                self.assert_parent_unchanged()

    @unittest.skipIf(os.name == "nt", "uses a POSIX executable fixture")
    def test_no_profile_file_invocation_preserves_raw_streams(self):
        stub_dir = Path(self.temp.name) / "bin"
        stub_dir.mkdir()
        stub = stub_dir / "gh"
        stub.write_text(
            "#!" + sys.executable + "\n"
            "import os, sys\n"
            "assert os.environ['GH_TOKEN'] == 'fixture-read-only-token'\n"
            "sys.stdout.write('日本語 without final newline')\n"
            "sys.stderr.write('stderr without final newline')\n"
            "sys.exit(23)\n",
            encoding="utf-8",
        )
        stub.chmod(0o700)
        result = subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-File", str(SCRIPT)],
            capture_output=True, text=True, encoding="utf-8", timeout=20,
            env=dict(os.environ, HOME=str(self.home), PATH=str(stub_dir), PYTHONIOENCODING="utf-8"),
        )
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stdout, "日本語 without final newline")
        self.assertEqual(result.stderr, "stderr without final newline")

    def test_bad_token_files_never_start_a_child(self):
        for contents in [None, "", "\n \n", "first\nsecond", "embedded space"]:
            with self.subTest(contents=contents):
                if contents is None:
                    self.token_file.unlink()
                else:
                    self.token_file.write_text(contents, encoding="utf-8")
                result = self.invoke()
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("ghro: cannot read", result.stderr)
                self.assertNotIn(TOKEN, result.stderr)
                self.assert_parent_unchanged()

    def test_unreadable_directory_token_never_starts_a_child(self):
        self.token_file.unlink()
        self.token_file.mkdir()
        result = self.invoke()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("ghro: cannot read", result.stderr)

    def test_missing_gh_executable_reports_a_failure(self):
        result = self.invoke(no_executable=True)
        self.assertEqual(result.returncode, 127)
        self.assertEqual(result.stdout, "")
        self.assertIn("ghro: gh executable was not found", result.stderr)
        self.assert_parent_unchanged()

    def test_profile_makes_script_discoverable_without_duplicate_path(self):
        with tempfile.TemporaryDirectory() as directory:
            profile_dir = Path(directory) / "powershell"
            (profile_dir / "bin").mkdir(parents=True)
            shutil.copy2(PROFILE, profile_dir / "profile.ps1")
            shutil.copy2(SCRIPT, profile_dir / "bin/ghro.ps1")
            runner = r"""
function global:Get-Command { return $null }
. $env:GHRO_TEST_PROFILE
. $env:GHRO_TEST_PROFILE
@{
    command = (Microsoft.PowerShell.Core\Get-Command ghro).Source
    occurrences = @($env:PATH -split [IO.Path]::PathSeparator |
        Where-Object { $_ -eq (Join-Path (Split-Path $env:GHRO_TEST_PROFILE) 'bin') }).Count
} | ConvertTo-Json
"""
            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-Command", runner],
                text=True, encoding="utf-8", capture_output=True, timeout=20,
                env=dict(os.environ, GHRO_TEST_PROFILE=str(profile_dir / "profile.ps1")),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            output = json.loads(result.stdout)
            self.assertEqual(Path(output["command"]), profile_dir / "bin/ghro.ps1")
            self.assertEqual(output["occurrences"], 1)


if __name__ == "__main__":
    unittest.main()
