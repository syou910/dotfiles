"""Contract tests using fake CLIs; these never contact model providers."""

import json
import os
from pathlib import Path
import signal
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest


PLUGIN_ROOT = Path(__file__).resolve().parents[1] / "plugins"
FAKE = """#!{python}
import json, os, pathlib, subprocess, sys, time
case = os.environ.get('FAKE_CASE', '')
if case == 'timeout':
    subprocess.Popen([sys.executable, '-c', 'import os,pathlib,signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); pathlib.Path(os.environ["FAKE_READY"]).write_text("ready"); time.sleep(1); pathlib.Path(os.environ["FAKE_SURVIVOR"]).write_text("alive"); time.sleep(5)'])
    time.sleep(20)
if case == 'failure':
    print('failure details', file=sys.stderr)
    sys.exit(7)
if case == 'error':
    print(json.dumps({{'type': 'error', 'error': {{'message': 'provider unavailable'}}}}))
elif case == 'agy_error':
    print(json.dumps({{'is_error': True, 'result': 'failed'}}))
else:
    print(json.dumps({{'argv': sys.argv[1:], 'cwd': os.getcwd(), 'result': '日本語 OK'}}))
"""


class DelegateContract:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.plugin = self.root / "plugin"
        (self.plugin / "scripts").mkdir(parents=True)
        self.script = self.plugin / "scripts/delegate.py"
        shutil.copyfile(PLUGIN_ROOT / self.backend / "scripts/delegate.py", self.script)
        shutil.copyfile(PLUGIN_ROOT / self.backend / "models.json", self.plugin / "models.json")
        self.config = json.loads((self.plugin / "models.json").read_text())
        self.cwd = self.root / "workspace with spaces"
        self.cwd.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("opencode", "agy"):
            cli = self.bin / name
            cli.write_text(FAKE.format(python=sys.executable))
            cli.chmod(0o700)
        self.task = self.root / "task.txt"
        self.task.write_text("日本語でレビュー。 Literal $(touch SENTINEL) `touch SENTINEL`", encoding="utf-8")
        self.output = self.root / "output"
        self.env = dict(os.environ, PATH=str(self.bin), FAKE_SURVIVOR=str(self.root / "survivor"),
                        FAKE_READY=str(self.root / "ready"))

    def invoke(self, backend=None, mode="task", extra=(), case="", stdin=None):
        self.env["FAKE_CASE"] = case
        args = [sys.executable, str(self.script), "--backend", backend or self.backend, "--cwd", str(self.cwd),
                "--mode", mode, "--task-file", "-" if stdin else str(self.task), *extra]
        return subprocess.run(args, input=stdin, text=True, capture_output=True, env=self.env, timeout=10)

    def execute(self, **kwargs):
        extra = ("--output-dir", str(self.output), *kwargs.pop("extra", ()))
        return self.invoke(extra=extra, **kwargs)

    def result(self):
        return json.loads((self.output / "result.json").read_text())

    def test_preserves_prompt_cwd_and_model(self):
        result = self.execute(mode="review", extra=("--model", "provider/model"))
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads((self.output / "stdout.txt").read_text())
        argv = response["argv"]
        prompt = argv[-1] if self.backend == "opencode" else argv[1]
        self.assertIn(self.task.read_text(), prompt)
        self.assertIn("do not edit files", prompt)
        self.assertEqual(argv[argv.index("--model") + 1], "provider/model")
        self.assertEqual(response["cwd"], str(self.cwd))
        self.assertFalse((self.cwd / "SENTINEL").exists())
        self.assertEqual(self.result()["status"], "completed")
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        for name in ("request.json", "result.json", "stdout.txt", "stderr.txt"):
            self.assertEqual(stat.S_IMODE((self.output / name).stat().st_mode), 0o600)
        request = json.loads((self.output / "request.json").read_text())
        self.assertNotIn("environment", request)
        self.assertEqual(request["model"], "provider/model")
        self.assertEqual(request["model_source"], "override")
        self.assertIsNone(request["profile"])

    def test_all_modes_models_and_permissions(self):
        for mode, profile in self.config["modes"].items():
            with self.subTest(mode=mode):
                output = self.root / mode
                result = self.invoke(mode=mode, extra=("--output-dir", str(output)))
                self.assertEqual(result.returncode, 0, result.stderr)
                argv = json.loads((output / "stdout.txt").read_text())["argv"]
                request = json.loads((output / "request.json").read_text())
                model = self.config["profiles"][profile]
                self.assertEqual(argv[argv.index("--model") + 1], model)
                self.assertEqual((request["profile"], request["model"], request["model_source"]),
                                 (profile, model, "default"))
                readonly = mode in ("review", "adversarial-review", "research")
                if self.backend == "opencode":
                    self.assertEqual(argv[:5], ["run", "--format", "json", "--dir", str(self.cwd)])
                    self.assertEqual("--agent" in argv, readonly)
                    if readonly:
                        self.assertEqual(argv[argv.index("--agent") + 1], "plan")
                    self.assertEqual(argv[-2], "--")
                    prompt = argv[-1]
                else:
                    self.assertEqual(argv[0], "--print")
                    self.assertEqual(argv[2:4], ["--output-format", "json"])
                    expected = "plan" if readonly else {"implement": "accept-edits", "task": "auto"}[mode]
                    self.assertEqual(argv[argv.index("--mode") + 1], expected)
                    prompt = argv[1]
                if readonly:
                    self.assertIn("do not edit files", prompt)
                if mode == "research":
                    self.assertIn("source URLs", prompt)
                    self.assertNotIn("actionable findings", prompt)
                if mode == "adversarial-review":
                    self.assertIn("counterexamples", prompt)
                    self.assertIn("verified actionable findings", prompt)
                self.assertNotIn("--dangerously-skip-permissions", argv)
                self.assertNotIn("--auto", argv)

    def test_stdin_and_dry_run_need_no_cli_or_output(self):
        self.env["PATH"] = ""
        result = self.invoke(extra=("--dry-run",), stdin="タスク\nSecond line")
        self.assertEqual(result.returncode, 0, result.stderr)
        request = json.loads(result.stdout)
        prompt = request["command"][-1] if self.backend == "opencode" else request["command"][2]
        self.assertIn("タスク\nSecond line", prompt)
        self.assertFalse(self.output.exists())

    def test_existing_output_is_preserved(self):
        self.output.mkdir()
        sentinel = self.output / "stdout.txt"
        sentinel.write_text("keep")
        result = self.execute()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(sentinel.read_text(), "keep")
        self.assertFalse((self.output / "request.json").exists())

    def test_profile_and_model_overrides(self):
        for profile in ("light", "standard", "advanced"):
            with self.subTest(profile=profile):
                result = self.invoke(mode="research", extra=("--dry-run", "--profile", profile))
                self.assertEqual(result.returncode, 0, result.stderr)
                request = json.loads(result.stdout)
                self.assertEqual((request["profile"], request["model"], request["model_source"]),
                                 (profile, self.config["profiles"][profile], "profile"))
        result = self.invoke(extra=("--dry-run", "--profile", "advanced", "--model", "custom/model"))
        self.assertEqual(result.returncode, 0, result.stderr)
        request = json.loads(result.stdout)
        self.assertEqual((request["model"], request["model_source"], request["profile"]),
                         ("custom/model", "override", None))

    def test_reads_plugin_config_instead_of_cwd(self):
        fake = dict(self.config, profiles={p: "wrong/model" for p in self.config["profiles"]})
        (self.cwd / "models.json").write_text(json.dumps(fake))
        result = self.invoke(extra=("--dry-run",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["model"], self.config["profiles"]["standard"])

    def test_invalid_configuration_prevents_cli_execution(self):
        path = self.plugin / "models.json"
        cases = [None, "{broken", "[]", json.dumps({}),
                 json.dumps(dict(self.config, profiles={"light": "", "standard": "x", "advanced": "y"})),
                 json.dumps(dict(self.config, profiles={"light": "x", "standard": 3, "advanced": "y"})),
                 json.dumps(dict(self.config, modes=dict(self.config["modes"], review="unknown"))),
                 json.dumps(dict(self.config, modes={}))]
        for index, content in enumerate(cases):
            with self.subTest(config=index):
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_text(content)
                result = self.execute(extra=("--model", "override/model"), case="timeout")
                self.assertEqual(result.returncode, 2)
                self.assertIn("configuration", result.stderr)
                self.assertFalse(self.output.exists())
                self.assertFalse((self.root / "ready").exists())

    def test_invalid_model_or_profile_fails(self):
        for extra in (("--model", ""), ("--model", "  "), ("--profile", "unknown")):
            with self.subTest(extra=extra):
                result = self.execute(extra=extra)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(self.output.exists())

    def test_backend_mismatch_fails_before_cli_execution(self):
        other = "agy" if self.backend == "opencode" else "opencode"
        result = self.execute(backend=other)
        self.assertEqual(result.returncode, 2)
        self.assertIn("backend", result.stderr)
        self.assertFalse(self.output.exists())

    def test_bad_output_parent_fails_before_running(self):
        result = self.invoke(extra=("--output-dir", str(self.root / "missing" / "output")))
        self.assertEqual(result.returncode, 2)

    def test_cli_failure_and_stderr_are_preserved(self):
        result = self.execute(case="failure")
        self.assertEqual(result.returncode, 7)
        self.assertEqual(self.result()["status"], "failed")
        self.assertIn("failure details", (self.output / "stderr.txt").read_text())

    def test_zero_exit_provider_errors_fail(self):
        for case in ("error", "agy_error"):
            with self.subTest(case=case):
                output = self.root / case
                result = self.invoke(extra=("--output-dir", str(output)), case=case)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads((output / "result.json").read_text())["status"], "provider_error")

    def test_timeout_stops_descendants_and_records_result(self):
        started = time.monotonic()
        result = self.execute(extra=("--timeout", "0.4"), case="timeout")
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual(self.result()["status"], "timeout")
        # The descendant ignores SIGTERM and writes this after one second if alive.
        time.sleep(1)
        self.assertFalse((self.root / "survivor").exists(), "child process survived timeout")

    def test_invalid_inputs_fail(self):
        for timeout in ("0", "-1", "nan", "inf"):
            with self.subTest(timeout=timeout):
                self.assertEqual(self.invoke(extra=("--dry-run", "--timeout", timeout)).returncode, 2)
        self.task.write_text("  \n")
        self.assertEqual(self.invoke(extra=("--dry-run",)).returncode, 2)

    def test_signals_stop_descendants_and_save_result(self):
        for signum, expected_code in ((signal.SIGTERM, 143), (signal.SIGINT, 130)):
            with self.subTest(signal=signum):
                output = self.root / f"signal-{signum}"
                ready = self.root / f"ready-{signum}"
                survivor = self.root / f"survivor-{signum}"
                env = dict(self.env, FAKE_CASE="timeout", FAKE_READY=str(ready),
                           FAKE_SURVIVOR=str(survivor))
                args = [sys.executable, str(self.script), "--backend", self.backend,
                        "--cwd", str(self.cwd), "--task-file", str(self.task),
                        "--output-dir", str(output), "--timeout", "20"]
                process = subprocess.Popen(args, env=env, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 5
                    while not ready.exists():
                        if process.poll() is not None or time.monotonic() > deadline:
                            self.fail("fake descendant did not become ready")
                        time.sleep(0.01)
                    process.send_signal(signum)
                    stdout, stderr = process.communicate(timeout=5)
                    self.assertEqual(process.returncode, expected_code, stderr)
                    self.assertEqual(json.loads(stdout)["status"], "interrupted")
                    self.assertEqual(json.loads((output / "result.json").read_text())["status"], "interrupted")
                    time.sleep(1)
                    self.assertFalse(survivor.exists(), "descendant survived wrapper signal")
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()

    def test_missing_cli_is_reported_before_output_is_created(self):
        self.env["PATH"] = ""
        result = self.execute()
        self.assertEqual(result.returncode, 2)
        self.assertIn("not found on PATH", result.stderr)
        self.assertFalse(self.output.exists())


class OpencodeRunnerTest(DelegateContract, unittest.TestCase):
    backend = "opencode"


class AgyRunnerTest(DelegateContract, unittest.TestCase):
    backend = "agy"


if __name__ == "__main__":
    unittest.main()
