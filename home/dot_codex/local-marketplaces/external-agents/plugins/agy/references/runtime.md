# Antigravity (Gemini via agy) runtime

This plugin is self-contained. Resolve the plugin root two directories above the active skill directory (`skills/<name>`), then use `<plugin-root>/scripts/delegate.py`. Always pass `--backend agy`; do not substitute another CLI or rely on a sibling plugin. Use `agy --print`, not the separate `gemini` executable. Authentication comes from the CLI's existing setup. The plugin's `models.json` fixes model defaults independently of the CLI's last-used model. Do not read credentials or alter provider settings.

## Cost and model routing

`models.json` defines the `light`, `standard`, and `advanced` profiles and assigns a profile to each mode. Normal review, implementation, and general tasks use `standard`; adversarial review uses `advanced`; information gathering uses `light`. Do not promote a normal review to an advanced model just because it looks complicated. If broader analysis is needed after research, return the evidence and explain the next step instead of escalating automatically.

Selection precedence is `--model` > `--profile` > the mode's configured profile. Forward an explicit model unchanged. The runner always passes the resolved model to the CLI and records it in request metadata. Missing or invalid configuration must fail visibly rather than fall back to the CLI default. Do not automatically retry with a more expensive model or another provider.

## Handoff and execution

A separate CLI session does not inherit this conversation. Put the objective, relevant context and paths, constraints, completion criteria, and appropriate checks in a UTF-8 task file. Pass only the context needed for the task; request a concise deliverable rather than entire file dumps. Honor explicit model/profile choices. Otherwise omit both options so the runner resolves the model from the active mode.

Create a private temporary directory outside the repository for the task file and results. The output directory's parent must exist; the output directory itself must be fresh. Run:

```sh
python3 <plugin-root>/scripts/delegate.py \
  --backend agy --mode <review|adversarial-review|implement|research|task> --cwd /absolute/project \
  --task-file /private/temp/task.txt --output-dir /private/temp/run
```

Use the mode specified by the active skill. `--profile light|standard|advanced`, `--model`, and `--timeout` are runner options; the timeout defaults to 600 seconds. `--dry-run` previews the actual model and invocation without contacting a provider. For stdin use `--task-file -`. Follow host shell conventions such as `rtk proxy` when required. Treat text after the skill invocation as the user's request, including optional profile/model/timeout preferences. Do not forward skill-level review arguments such as `--base` directly to the runner: resolve them into the task's review scope.

The runner saves `request.json`, `result.json`, `stdout.txt`, and `stderr.txt`. Read the result metadata and CLI output; the runner's own stdout contains status, not the agent's answer. Surface authentication, permission, model, or timeout failures without retrying with broader permissions. The wrapper handles timeout and SIGINT/SIGTERM by stopping the child process group. It is a foreground runner; do not advertise tracked background jobs, session transfer, or status/result/cancel commands.

## Execution boundaries

The wrapper provides no filesystem sandbox. Review, adversarial review, and research select the backend's plan agent/mode and instruct it not to edit, but do not enforce OS-level read-only access. Run within the host's permitted execution policy. Never add permission-skipping flags or assume the CLI inherits Codex's behavioral instructions. If enforced isolation is required but unavailable, explain that limitation before running.

For editing work, inspect local changes and avoid overlapping edits. Prefer a separate Git worktree when it meaningfully isolates concurrent work. Worktrees are an integration boundary, not a security sandbox. Preserve unrelated work. The handoff must keep the child within its task and prevent recursive delegation.

## Assess the result

Verify review findings against the source. For edits, inspect the actual diff and run checks appropriate to the change before integrating. Report Antigravity (Gemini via agy), the actual model selected, relevant findings or changes, checks actually performed, the output path, and remaining limitations. A successful process exit is not proof of task completion.
