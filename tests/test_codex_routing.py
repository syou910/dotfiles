"""Contract tests for the single Codex command-rewriting hook."""

import base64
from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "home/dot_local/bin/executable_codex-rtk-hadron"
)


def payload(command="git status", **overrides):
    event = {
        "hook_event_name": "PreToolUse",
        "permission_mode": "default",
        "tool_name": "Bash",
        "tool_input": {"command": command, "description": "routing probe"},
    }
    event.update(overrides)
    return json.dumps(event).encode()


def response(data=b"", returncode=0):
    return subprocess.CompletedProcess([], returncode, stdout=data, stderr=b"")


def decision(kind, command="rtk git status"):
    fields = {
        "hookEventName": "PreToolUse",
        "permissionDecision": kind,
        "permissionDecisionReason": "upstream decision",
    }
    if command is not None:
        fields["updatedInput"] = {"command": command, "description": "preserved"}
    return json.dumps({"hookSpecificOutput": fields}, indent=2).encode() + b"\n"


class CodexRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = runpy.run_path(str(SCRIPT))
        cls.route = staticmethod(module["route"])
        cls.binaries = [Path(module[k]) for k in ("RTK", "HADRON")]

    def assert_passthrough(self, output):
        self.assertEqual(json.loads(output), {})

    def assert_invocation(self, call, program, arguments, data):
        argv = call.args[0] if call.args else call.kwargs["args"]
        self.assertIsInstance(argv, (tuple, list))
        self.assertEqual(Path(argv[0]).name, program)
        self.assertEqual(list(argv[1:]), arguments)
        self.assertEqual(call.kwargs["input"], data)
        self.assertFalse(call.kwargs.get("shell", False))

    def test_rtk_decisions_are_returned_unchanged(self):
        for kind in ("allow", "deny", "ask"):
            with self.subTest(kind=kind):
                data = payload()
                emitted = decision(kind, None if kind != "allow" else "rtk git status")
                with patch("subprocess.run", return_value=response(emitted)) as run:
                    self.assertEqual(self.route(data), emitted)
                self.assertEqual(run.call_count, 1)
                self.assert_invocation(run.call_args, "rtk", ["hook", "codex"], data)

    def test_only_rtk_passthrough_reaches_hadron(self):
        for empty in (b"", b" \n", b"{}", b" { }\n"):
            with self.subTest(output=empty):
                data = payload("python3 -c 'print(1)'")
                emitted = decision("allow", "'/home/example/.local/bin/hadron' wrap --b64 abc")
                with patch(
                    "subprocess.run",
                    side_effect=[response(empty), response(emitted)],
                ) as run:
                    self.assertEqual(self.route(data), emitted)
                self.assertEqual(run.call_count, 2)
                self.assert_invocation(run.call_args_list[0], "rtk", ["hook", "codex"], data)
                self.assert_invocation(
                    run.call_args_list[1],
                    "hadron",
                    ["hook", "decide", "--client", "codex"],
                    data,
                )

    def test_rtk_error_never_creates_new_permission(self):
        for result in (
            response(b"", 1),
            response(b"not JSON"),
            response(b"[]"),
            response(b"null"),
            response(b'{"hookSpecificOutput": {"permissionDecision": "allow"}}', 1),
        ):
            with self.subTest(result=result):
                with patch("subprocess.run", return_value=result) as run:
                    self.assert_passthrough(self.route(payload()))
                self.assertEqual(run.call_count, 1)

    def test_hadron_error_never_creates_new_permission(self):
        for result in (
            response(b"", 1),
            response(b"not JSON"),
            response(b"[]"),
        ):
            with self.subTest(result=result):
                with patch(
                    "subprocess.run", side_effect=[response(), result]
                ) as run:
                    self.assert_passthrough(self.route(payload()))
                self.assertEqual(run.call_count, 2)

    def test_blocking_exit_is_preserved_at_either_stage(self):
        rejection = subprocess.CompletedProcess([], 2, stdout=b"", stderr=b"blocked")
        for stages in ([rejection], [response(), rejection]):
            with self.subTest(stages=len(stages)), patch("subprocess.run", side_effect=stages) as run:
                with redirect_stderr(StringIO()) as message, self.assertRaises(SystemExit) as blocked:
                    self.route(payload())
                self.assertEqual(blocked.exception.code, 2)
                self.assertEqual(message.getvalue(), "blocked")
                self.assertEqual(run.call_count, len(stages))

    def test_unavailable_or_timed_out_hook_preserves_normal_execution(self):
        for error in (
            FileNotFoundError("hook executable unavailable"),
            subprocess.TimeoutExpired(["rtk", "hook", "codex"], 1),
        ):
            for stage in ("rtk", "hadron"):
                with self.subTest(error=type(error).__name__, stage=stage):
                    side_effect = [error] if stage == "rtk" else [response(), error]
                    with patch("subprocess.run", side_effect=side_effect) as run:
                        self.assert_passthrough(self.route(payload()))
                    self.assertEqual(run.call_count, 1 if stage == "rtk" else 2)

    def test_two_passthrough_responses_leave_explicit_bypass_unchanged(self):
        for command in ("rtk proxy git status", "rtk bypass git status"):
            with self.subTest(command=command):
                data = payload(command)
                with patch("subprocess.run", return_value=response()) as run:
                    self.assert_passthrough(self.route(data))
                for call in run.call_args_list:
                    self.assertEqual(call.kwargs["input"], data)

    def test_unrelated_or_malformed_event_does_not_run_hooks(self):
        for data in (
            b"not JSON",
            b"[]",
            b"null",
            b"{}",
            payload("x" * (1 << 20)),
            payload(hook_event_name="PostToolUse"),
            payload(tool_name="Read"),
            payload(tool_input={}),
            payload(tool_input={"command": ""}),
            payload(tool_input={"command": ["git", "status"]}),
        ):
            with self.subTest(data=data):
                with patch("subprocess.run") as run:
                    self.assert_passthrough(self.route(data))
                run.assert_not_called()

    def test_unknown_or_missing_permission_mode_leaves_native_checks_in_control(self):
        event = json.loads(payload())
        event.pop("permission_mode")
        for data in (
            json.dumps(event).encode(),
            payload(permission_mode="future-mode"),
            payload(permission_mode=None),
            payload(permission_mode=[]),
            payload(permission_mode={}),
        ):
            with self.subTest(data=data):
                with patch("subprocess.run") as run:
                    self.assert_passthrough(self.route(data))
                run.assert_not_called()

    def test_user_shell_syntax_is_only_sent_as_stdin(self):
        command = "echo '$(touch /tmp/should-not-run)' ; printf '%s' `id`"
        data = payload(command)
        with patch("subprocess.run", return_value=response()) as run:
            self.assert_passthrough(self.route(data))
        self.assertGreaterEqual(run.call_count, 1)
        for call in run.call_args_list:
            argv = call.args[0] if call.args else call.kwargs["args"]
            self.assertNotIn(command, argv)
            self.assertEqual(call.kwargs["input"], data)
            self.assertFalse(call.kwargs.get("shell", False))

    def test_installed_providers_with_isolated_settings(self):
        if not all(os.access(p, os.X_OK) for p in self.binaries):
            self.skipTest("requires RTK and Hadron")
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {
            "HOME": home, "XDG_CONFIG_HOME": home + "/.config",
            "XDG_DATA_HOME": home + "/.local/share", "PATH": os.environ["PATH"],
        }, clear=True):
            def rewritten(command):
                output = json.loads(self.route(payload(command)))
                update = output["hookSpecificOutput"]["updatedInput"]
                self.assertEqual(update["description"], "routing probe")
                return update["command"]

            self.assertEqual(rewritten("git status"), "rtk git status")
            original = "python3 -c 'print(4217)'"
            wrapped = rewritten(original)
            self.assertIn("hadron", wrapped)
            encoded = wrapped.split(" wrap --b64 ", 1)[1]
            self.assertEqual(base64.b64decode(encoded + "==").decode(), original)
            for prefix in ("rtk", "rtk proxy", "rtk bypass"):
                self.assert_passthrough(self.route(payload(prefix + " git status")))


if __name__ == "__main__":
    unittest.main()
