---
name: lavish
description: "Use when creating or presenting an HTML artifact, visual review page, or when the operator asks for a Lavish artifact."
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

Always default to dark mode unless the operator asks for light mode.

Write the artifact in a directory of its own outside the repository (e.g. a
subdirectory in session scratch), holding only the artifact and its assets:
Lavish serves sibling files to the browser. Quote paths in shell commands.
Don't share or publish outside Lavish unless asked.

Start or resume the session with `lavish-axi "<file>" --no-open` — never open
the browser automatically, as uninvited tabs steal focus. Start the feedback
listener (`lavish-axi poll "<file>"`, without `--timeout-ms`) as a
completion-aware background task if the harness supports it so its completion
wakes you, and print the returned local URL so the operator can open it when
ready. If the harness has no completion-aware background facility, print the
URL first and then poll in the foreground (never use `nohup`, `&`, or
`disown`). If the poll times out, restart it. When handing back a final reply
without polling again, use `lavish-axi reply "<file>" --agent-reply "..."`.

Build what you were asked for; otherwise infer it from the conversation.
