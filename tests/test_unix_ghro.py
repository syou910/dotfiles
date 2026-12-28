"""Run the Unix wrapper with a disposable home and a fake gh executable."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "home/dot_local/bin/executable_ghro"


@unittest.skipIf(os.name == "nt", "POSIX shell wrapper")
class UnixGhroTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name) / "test home"
        self.token = home / ".config/ghro/token"
        self.token.parent.mkdir(parents=True)
        self.env = {
            "HOME": str(home), "PATH": f"{home}:/usr/bin:/bin", "GH_TOKEN": "parent",
            "GITHUB_TOKEN": "parent", "GH_ENTERPRISE_TOKEN": "parent",
            "GITHUB_ENTERPRISE_TOKEN": "parent", "GH_HOST": "other.example",
        }
        gh = home / "gh"
        gh.write_text("""#!/bin/sh
test "$GH_TOKEN" = "fixture" || exit 2
test "$GH_CONFIG_DIR" = "$HOME/.config/ghro" || exit 3
test "$GH_HOST" = "github.com" || exit 4
test -z "$GITHUB_TOKEN$GH_ENTERPRISE_TOKEN$GITHUB_ENTERPRISE_TOKEN" || exit 5
printf '%s\\n' "$@"
exit 23
""")
        gh.chmod(0o700)

    def invoke(self):
        return subprocess.run(["/bin/sh", WRAPPER, "api", "two words"], env=self.env,
                              text=True, capture_output=True)

    def test_forwards_arguments_and_uses_only_local_token(self):
        self.token.write_text("fixture\n")
        result = self.invoke()
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stdout, "api\ntwo words\n")

    def test_no_fallback_to_parent_credentials(self):
        for value in (None, "", " ", "first\nsecond"):
            with self.subTest(value=value):
                if value is not None:
                    self.token.write_text(value)
                result = self.invoke()
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("parent", result.stderr)
