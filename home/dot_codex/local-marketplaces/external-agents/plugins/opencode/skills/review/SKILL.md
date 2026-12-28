---
name: review
description: Ask OpenCode to review code, a diff, or a design when the user requests opencode review. Inspection only; use rescue for fixes.
---

# OpenCode review

Invoke as `$opencode:review`, optionally followed by a review scope, focus, `--base <ref>`, `--model <model>`, or `--timeout <seconds>`.

Read [the runtime instructions](../../references/runtime.md). Run only this plugin's runner with `--backend opencode --mode review`. This uses the configured `standard` model. Forward an explicit `--profile` or `--model` if supplied. Use `$opencode:adversarial-review` for an explicitly requested challenge review; do not escalate ordinary reviews automatically.

Determine the requested scope first. For `--base <ref>`, use the merge-base with HEAD and describe the branch diff in the task; also identify relevant local changes separately. Without an explicit scope, inspect Git status and review staged, unstaged, and untracked work. If there are no local changes, use an evident branch base; ask for the target when it cannot be inferred. For a requested file or design review, use that scope instead.

Include the exact scope, any custom focus, relevant repository instructions, and enough context for an independent review. Request actionable findings with severity, file/line evidence, and an explanation of the failure. Findings may be empty. Do not ask the receiving agent to fix issues or make edits. Verify findings before reporting them. If the user also requested fixes, handle that separately through `$opencode:rescue` or Codex after presenting the review evidence.
