"""Check code-to-Zed argument forwarding without starting an editor."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_local/bin/executable_code"
BASH = "/bin/bash" if sys.platform == "darwin" else shutil.which("bash")


@unittest.skipUnless(BASH and os.name != "nt", "requires a Unix Bash")
class CodeCompatibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dotfiles-code-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.record = self.directory / "invocation.json"
        stub = self.directory / "zed"
        stub.write_text(
            "#!" + sys.executable + "\n"
            "import json, os, pathlib, sys\n"
            "pathlib.Path(os.environ['CODE_TEST_RECORD']).write_text(\n"
            "    json.dumps({'argv': sys.argv[1:], 'stdin': sys.stdin.read()}))\n"
            "sys.stdout.write('zed fixture stdout')\n"
            "sys.stderr.write('zed fixture stderr')\n"
            "sys.exit(int(os.environ.get('CODE_TEST_EXIT', '0')))\n",
            encoding="utf-8",
        )
        stub.chmod(0o700)
        self.environment = dict(os.environ, PATH=str(self.directory), CODE_TEST_RECORD=str(self.record))

    def invoke(self, *arguments, stdin=""):
        return subprocess.run(
            [BASH, str(SCRIPT), *arguments], env=self.environment, cwd=self.directory,
            input=stdin, capture_output=True, text=True, timeout=10,
        )

    def assert_forwarded(self, original, expected):
        result = self.invoke(*original)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.record.read_text())["argv"], expected)

    def test_paths_window_and_goto_options(self):
        for original, expected in [
            ([], []),
            (["."], ["."]),
            (["-r", "project folder"], ["--existing", "project folder"]),
            (["--reuse-window", "project folder"], ["--existing", "project folder"]),
            (["-n", "new folder"], ["--new", "new folder"]),
            (["--new-window", "new folder"], ["--new", "new folder"]),
            (["-g", "file with spaces.py:12:3"], ["file with spaces.py:12:3"]),
            (["--goto", "file.py:12"], ["file.py:12"]),
            (["--wait", "project folder"], ["--wait", "project folder"]),
            (["-r", "--wait", "-g", "file.py:4:2"], ["--existing", "--wait", "file.py:4:2"]),
        ]:
            with self.subTest(arguments=original):
                self.assert_forwarded(original, expected)

    def test_diff_preserves_both_paths_and_repeated_pairs(self):
        for option in ("-d", "--diff"):
            with self.subTest(option=option):
                self.assert_forwarded(
                    [option, "old file", "new file", "-d", "other old", "other new"],
                    ["--diff", "old file", "new file", "--diff", "other old", "other new"],
                )

    def test_direct_options_and_literal_paths(self):
        for option in ("-w", "--wait", "-a", "--add", "-v", "--version", "-h", "--help"):
            with self.subTest(option=option):
                self.assert_forwarded([option], [option])
        paths = ["日本語 path", 'a"b', "$(touch sentinel)", "`touch sentinel`", "a;b"]
        self.assert_forwarded(paths, paths)
        self.assertFalse((self.directory / "sentinel").exists())
        self.assert_forwarded(["--", "-n", "-file name"], ["--", "-n", "-file name"])

    def test_missing_operands_and_unknown_options_do_not_start_zed(self):
        cases = [
            ["-g"], ["--goto"], ["--goto", ""], ["-g", "--wait"],
            ["-d"], ["--diff", "old"], ["-d", "old", ""],
            ["-d", "--wait", "new"], ["-d", "old", "--wait"],
            ["--install-extension", "sample"], ["--user-data-dir", "example"],
            ["--goto=file.py:1"], ["--unknown"], ["file.py", "--unknown"],
        ]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                result = self.invoke(*arguments)
                self.assertEqual(result.returncode, 2)
                self.assertIn("code (Zed):", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(self.record.exists())

    def test_stdin_streams_and_exit_status_are_forwarded(self):
        self.environment["CODE_TEST_EXIT"] = "23"
        result = self.invoke("-", stdin="text from stdin\n日本語\n")
        self.assertEqual(result.returncode, 23)
        self.assertEqual(result.stdout, "zed fixture stdout")
        self.assertEqual(result.stderr, "zed fixture stderr")
        self.assertEqual(json.loads(self.record.read_text()), {
            "argv": ["-"], "stdin": "text from stdin\n日本語\n",
        })

    def test_missing_zed_executable_reports_failure(self):
        (self.directory / "zed").unlink()
        result = self.invoke(".")
        self.assertEqual(result.returncode, 127)
        self.assertFalse(self.record.exists())


if __name__ == "__main__":
    unittest.main()
