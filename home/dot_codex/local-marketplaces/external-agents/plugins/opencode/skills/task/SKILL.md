---
name: task
description: Give OpenCode a scoped general task, such as investigation, planning, comparison, or writing, when the user requests opencode. Use review for reviews and rescue for implementation or fixes.
---

# OpenCode task

Invoke as `$opencode:task <request>`, with optional `--model <model>` and `--timeout <seconds>`.

Read [the runtime instructions](../../references/runtime.md). Run only this plugin's runner with `--backend opencode --mode task`. This uses the configured `standard` model. Forward an explicit `--profile` or `--model` if supplied. When the request is just gathering facts, file locations, or references, use `$opencode:research` and its light model.

Delegate the user's objective with the relevant context, permitted actions and files, expected deliverable, and completion criteria. This route is not limited to code. For a review use `$opencode:review`; for requested fixes or implementation prefer `$opencode:rescue`. If the request does not permit edits, explicitly say so in the handoff.

The runner's task mode does not itself imply permission to edit unrelated files, send messages, publish, or change external services. If the requested task needs a capability the runner does not support, explain the limitation rather than claiming it ran. Read and assess the actual deliverable before reporting completion.
