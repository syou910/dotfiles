---
name: adversarial-review
description: Ask Antigravity (Gemini via agy) to challenge assumptions, designs, and failure scenarios with the advanced model when explicitly requested. Use review for ordinary code review.
---

# Antigravity (Gemini via agy) adversarial review

Invoke as `$agy:adversarial-review <scope or claim to challenge>`, optionally with `--base <ref>`, `--profile <profile>`, `--model <model>`, or `--timeout <seconds>`.

Read [the runtime instructions](../../references/runtime.md). Run this plugin's runner with `--backend agy --mode adversarial-review`. This mode selects the configured `advanced` model by default and requests no edits.

Include the claim or design to challenge, relevant code, constraints, and the strongest known justification for the current approach. For branch review, resolve `--base` into a concrete merge-base diff scope before the handoff. If the target is unclear, identify it from the conversation or ask. Ask the receiving agent to find counterexamples, unsafe assumptions, concurrency or boundary failures, and viable alternative explanations. Require it to check the proposed counterexamples against the implementation and report evidence and impact. Distinguish confirmed defects from open questions; do not manufacture findings.

Use this route for an explicitly requested adversarial review, not as an automatic upgrade of ordinary reviews. Verify returned claims against the source. Report findings without applying fixes; use `$agy:rescue` separately when fixes are authorized.
