#!/usr/bin/env python3
"""Run a bounded task through a locally authenticated external agent CLI."""

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

MODES = ("review", "adversarial-review", "implement", "research", "task")
PROFILES = ("light", "standard", "advanced")
READ_ONLY_MODES = ("review", "adversarial-review", "research")


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend", choices=("opencode", "agy"), required=True)
    p.add_argument("--cwd", type=Path, required=True)
    p.add_argument("--task-file", required=True, help="UTF-8 task file, or - for stdin")
    p.add_argument("--mode", choices=MODES, default="task")
    p.add_argument("--profile", choices=PROFILES)
    p.add_argument("--model")
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--output-dir", type=Path)
    p.add_argument("--dry-run", action="store_true")
    return p


def resolve_model(args):
    config_path = Path(__file__).resolve().parent.parent / "models.json"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read plugin model configuration {config_path}: {exc}") from exc
    if not isinstance(config, dict) or config.get("backend") != args.backend:
        raise ValueError(f"plugin model configuration backend must match --backend {args.backend}")
    profiles, modes = config.get("profiles"), config.get("modes")
    if not isinstance(profiles, dict) or not isinstance(modes, dict):
        raise ValueError("plugin model configuration requires profiles and modes objects")
    for profile in PROFILES:
        model = profiles.get(profile)
        if not isinstance(model, str) or not model.strip():
            raise ValueError(f"plugin model configuration has missing or empty model for profile {profile}")
    for mode in MODES:
        if modes.get(mode) not in PROFILES:
            raise ValueError(f"plugin model configuration has missing or unknown profile for mode {mode}")
    if args.model is not None:
        if not args.model.strip():
            raise ValueError("--model must not be empty")
        return None, args.model, "override"
    profile = args.profile or modes[args.mode]
    return profile, profiles[profile], "profile" if args.profile else "default"


def make_prompt(task, mode):
    rules = (
        "Complete only the task below in the supplied working directory. "
        "Follow applicable repository instructions. Do not delegate to other agents. "
        "Do not commit, push, publish, send messages, or modify external services. "
        "Use the configured model service only for this task; do not send workspace "
        "data to other external services. Do not expose credentials. "
        "If permissions or missing information prevent completion, report that limitation. "
        "Report the outcome, relevant paths, changes, checks actually performed, and "
        "unresolved issues. Do not claim a check passed unless you ran it."
    )
    if mode == "review":
        rules += (
            " This is a review: do not edit files or run commands with modifying "
            "side effects. Report actionable findings with file paths, line numbers, "
            "severity, and supporting evidence. State when no findings were identified."
        )
    elif mode == "adversarial-review":
        rules += (
            " This is an adversarial review: do not edit files or run commands with "
            "modifying side effects. Challenge assumptions, examine failure scenarios "
            "and counterexamples, and report only verified actionable findings with "
            "paths, line numbers, severity, and evidence. Distinguish unverified "
            "hypotheses from confirmed findings."
        )
    elif mode == "research":
        rules += (
            " This is research: do not edit files or run commands with modifying "
            "side effects. Gather information relevant to the question and cite "
            "supporting file paths, line numbers, or source URLs. Explain conclusions "
            "and uncertainties in a format suited to the question."
        )
    elif mode == "implement":
        rules += " Implement the requested change and run relevant checks within scope."
    return rules + "\n\nTask:\n" + task


def command(args, prompt):
    if args.backend == "opencode":
        cmd = ["opencode", "run", "--format", "json", "--dir", str(args.cwd)]
        if args.mode in READ_ONLY_MODES:
            cmd += ["--agent", "plan"]
        cmd += ["--model", args.model]
        return cmd + ["--", prompt]
    mode = "plan" if args.mode in READ_ONLY_MODES else {"implement": "accept-edits", "task": "auto"}[args.mode]
    cmd = ["agy", "--print", prompt, "--output-format", "json", "--mode", mode]
    cmd += ["--model", args.model]
    return cmd


def write_json(path, value):
    with path.open("x", encoding="utf-8") as f:
        os.chmod(path, 0o600)
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def provider_failed(path):
    """Recognize JSON and NDJSON error results even if the CLI exits zero."""
    data = path.read_text(encoding="utf-8", errors="replace")
    try:
        records = [json.loads(data)]
    except ValueError:
        records = []
        for line in data.splitlines():
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
    for record in records:
        if not isinstance(record, dict):
            continue
        if (record.get("is_error") is True or record.get("type") == "error"
                or record.get("error") or str(record.get("subtype", "")).startswith("error")):
            return True
    return False


def stop_group(process):
    """Stop the session, including descendants which may outlive its leader."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    # Always escalate for descendants, even when the leader exits on SIGTERM.
    time.sleep(0.2)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def run(args):
    args.cwd = args.cwd.expanduser().resolve(strict=True)
    if not args.cwd.is_dir():
        raise ValueError("--cwd must be an existing directory")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError("--timeout must be a finite positive number")
    profile, args.model, model_source = resolve_model(args)
    task = (sys.stdin.read() if args.task_file == "-" else
            Path(args.task_file).expanduser().read_text(encoding="utf-8"))
    if not task.strip():
        raise ValueError("task must not be empty")
    prompt = make_prompt(task, args.mode)
    cmd = command(args, prompt)
    request = {"backend": args.backend, "mode": args.mode, "profile": profile,
               "model": args.model, "model_source": model_source,
               "cwd": str(args.cwd), "timeout_seconds": args.timeout, "command": cmd}
    if args.dry_run:
        print(json.dumps(request, ensure_ascii=False, indent=2))
        return 0
    if args.output_dir is None:
        raise ValueError("--output-dir is required unless --dry-run is used")
    executable = shutil.which(args.backend)
    if executable is None:
        raise ValueError(f"{args.backend} was not found on PATH")
    cmd[0] = executable
    output = args.output_dir.expanduser().absolute()
    # A fresh directory avoids overwriting prior results and following old symlinks.
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(output, 0o700)
    write_json(output / "request.json", request)
    started = time.monotonic()
    status = "failed"
    exit_code = None
    error = None
    interrupted_signal = None

    def mark_interrupted(signum, frame):
        # Record rather than raise during Popen so we always retain its handle.
        nonlocal interrupted_signal
        interrupted_signal = signum

    with (output / "stdout.txt").open("xb") as stdout, (output / "stderr.txt").open("xb") as stderr:
        os.chmod(output / "stdout.txt", 0o600)
        os.chmod(output / "stderr.txt", 0o600)
        previous_sigterm = signal.signal(signal.SIGTERM, mark_interrupted)
        try:
            process = subprocess.Popen(cmd, cwd=args.cwd, stdin=subprocess.DEVNULL,
                                       stdout=stdout, stderr=stderr, shell=False,
                                       start_new_session=True)
            try:
                deadline = time.monotonic() + args.timeout
                while True:
                    if interrupted_signal is not None:
                        stop_group(process)
                        exit_code = process.returncode
                        status = "interrupted"
                        break
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(cmd, args.timeout)
                    try:
                        exit_code = process.wait(timeout=min(remaining, 0.1))
                    except subprocess.TimeoutExpired:
                        continue
                    if interrupted_signal is not None:
                        # A signal can arrive alongside the leader's exit.
                        stop_group(process)
                        status = "interrupted"
                    else:
                        status = "completed" if exit_code == 0 else "failed"
                    break
            except subprocess.TimeoutExpired:
                stop_group(process)
                exit_code = process.returncode
                status = "timeout"
            except KeyboardInterrupt:
                stop_group(process)
                exit_code = process.returncode
                status = "interrupted"
        except OSError as exc:
            error = str(exc)
        finally:
            signal.signal(signal.SIGTERM, previous_sigterm)
    if status == "completed" and provider_failed(output / "stdout.txt"):
        status = "provider_error"
    result = {"status": status, "exit_code": exit_code,
              "elapsed_seconds": round(time.monotonic() - started, 3),
              "output_dir": str(output)}
    if error:
        result["error"] = error
    write_json(output / "result.json", result)
    print(json.dumps(result, ensure_ascii=False))
    if status == "completed":
        return 0
    if status == "timeout":
        return 124
    if status == "interrupted":
        return 128 + interrupted_signal if interrupted_signal is not None else 130
    return exit_code if exit_code is not None and 0 < exit_code < 256 else 1


def main():
    args = parser().parse_args()
    try:
        return run(args)
    except (OSError, ValueError) as exc:
        print(f"delegate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
