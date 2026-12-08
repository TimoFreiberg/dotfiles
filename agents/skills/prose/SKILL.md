---
name: prose
description: "Use when writing, editing, or making nontrivial human-facing prose read naturally (PR descriptions, review comments, ticket descriptions, briefs, docs, comments, or commit messages)."
---

Give a writer subagent (`model_override: "mg:docs"`) the text to polish, or
what to draft from (the diff, ticket, notes), the resolved absolute path to
[references/voice.md](references/voice.md), and who will read it, where, and
what they already know ("the PR author, who wrote this code", "a colleague who
knows the product but not this change"). Leave length and style to the writer.
Don't add your own guesses about what the reader lacks. Tell it to load
`polytoken:reducing-tensorprose`, follow `voice.md` (where they differ,
`voice.md` wins), and verify every claim against the code or supplied context.

For a range (default: the current change), the writer polishes its changed
comments, docs, and commit messages. Their reader knows the product but not
this work.

Then dispatch `tensorprose-editor` with the resulting text, the resolved
absolute path to `voice.md` as governing style rules (noting that `voice.md`
wins where it differs from `polytoken:reducing-tensorprose`, and to apply the
section for the kind of text being reviewed), the reader and purpose, and the
evidence needed to verify claims. `tensorprose-editor` only has `file_read`:
for a range, write `jj diff --git -r <range>` and the range's commit
descriptions (`jj log -r <range> -T description`) to a scratch file and pass
its path; inline any other draft or context it cannot read as a file. Ask it to
flag any claim the evidence doesn't support, any term the codebase doesn't use,
and (for PR descriptions) any paragraph that can be cut in half without losing
a surface change, critical caveat, or non-obvious why. Send its findings back
to the writer with `resume_from` (preserving claims, conditions, uncertainty,
and code accuracy when applying edits). Stop when the reviewer has nothing
material (with no missing inputs in `limitations`), or after two rounds
(resuming the reviewer with `resume_from` for round 2).

When you are the writer, or editing a small piece directly without subagents
(or running a writer-only pass), load `polytoken:reducing-tensorprose` and
follow [references/voice.md](references/voice.md) without dispatching an
editor.
