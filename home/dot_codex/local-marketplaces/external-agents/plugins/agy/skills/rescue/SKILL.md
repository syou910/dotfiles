---
name: rescue
description: Delegate investigation, debugging, fixes, or implementation to Antigravity (Gemini via agy) when the user asks agy to take over the work. Use review for inspection only, and task for other requests.
---

# Antigravity (Gemini via agy) rescue

Invoke as `$agy:rescue <problem or task>`, with optional `--model <model>` and `--timeout <seconds>`.

Read [the runtime instructions](../../references/runtime.md). Run only this plugin's runner with `--backend agy --mode implement`. This uses the configured `standard` model. Forward an explicit `--profile` or `--model` if supplied. For information gathering without changes, prefer `$agy:research` and its light model.

Give the receiving agent the objective, relevant code and current failure, reproduction steps or failing checks when available, approaches already tried, permitted files, constraints, and completion criteria. Preserve the user's requested scope: an investigation-only request must remain investigation only, even though this route supports edits. If no problem or objective can be inferred from the conversation, ask for it.

When edits are requested, allow the agent to investigate, implement a focused fix or feature, and run appropriate checks. Inspect existing changes first and avoid concurrent edits to the same files. After it returns, check the diff and validate the claimed result before accepting it. Report any unresolved issue instead of starting an unbounded retry loop. Do not promise full conversation transfer or automatic session resumption.
