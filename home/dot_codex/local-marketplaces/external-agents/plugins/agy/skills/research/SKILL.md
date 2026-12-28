---
name: research
description: Collect source evidence, file locations, documentation, or facts with Antigravity (Gemini via agy)'s light profile when requested. Use task for broader analysis and rescue for changes.
---

# Antigravity (Gemini via agy) research

Invoke as `$agy:research <question or information to gather>`, with optional `--profile <profile>`, `--model <model>`, or `--timeout <seconds>`.

Read [the runtime instructions](../../references/runtime.md). Run this plugin's runner with `--backend agy --mode research`. This mode selects the configured `light` model and requests no edits.

Give the receiving agent a bounded information-gathering question, relevant directories or sources, the facts to collect, and any freshness requirements. Request a concise answer with file paths and line numbers or source URLs, separating observed facts from inferences and missing information. Prefer targeted searches and excerpts over exhaustive repository dumps. For facts available locally, use the local source rather than introducing an external dependency.

Return checked evidence and gaps. This route does not implement fixes or perform an adversarial review. If the result needs deeper interpretation, explain the next step; do not rerun on a higher-cost model automatically.
