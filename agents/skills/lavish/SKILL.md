---
name: lavish
description: "Use when the operator explicitly asks for an HTML or Lavish artifact, or when another skill such as review-brief says to present via Lavish."
license: MIT
---
<!-- Adapted from https://github.com/kunchenguid/lavish-axi/blob/main/skills/lavish/SKILL.md; see LICENSE. -->

`lavish-axi` serves agent-written HTML in the browser so the operator can
annotate it and send feedback back to you.

Workflow, design, and playbook guidance live in the CLI, not here. Before
writing HTML, read:

- `lavish-axi --help`: commands and the review loop
- `lavish-axi reply --help`: hand back a result and exit
- `lavish-axi design`: design direction and snippets
- `lavish-axi playbook <id>` for each matching playbook

Write the artifact in a directory of its own outside the repository (e.g. a
subdirectory in session scratch), holding only the artifact and its assets:
Lavish serves sibling files to the browser. Quote paths in shell commands.
Don't share or publish outside Lavish unless asked.

Open or resume the session with `lavish-axi "<file>"` and print the URL so
the operator can open it when ready. Wait for feedback by running
`lavish-axi poll "<file>"` with `shell_exec`, `background: true`, a
descriptive job name, and a long explicit `timeout_seconds` (don't pass
Lavish's `--timeout-ms`). Its completion wakes you; don't block on it. If it
times out, restart it. Reply with
`lavish-axi reply "<file>" --agent-reply "..."`.

Build what you were asked for; otherwise infer it from the conversation.
