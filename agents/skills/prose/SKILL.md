---
name: prose
description: "Use when writing, editing, or making nontrivial human-facing prose read naturally (PR descriptions, review comments, ticket descriptions, briefs, docs, comments, or commit messages)."
---

Give a writer subagent (`model_override: "mg:docs"`) the text to polish, or
what to draft from (the diff, ticket, notes), the resolved path to
[references/voice.md](references/voice.md), and who will read it, where, and
what they already know ("the PR author, who wrote this code", "a colleague who
knows the product but not this change"). Leave length and style to the writer.
Don't add your own guesses about what the reader lacks. Tell it to aim for
first-pass comprehension (lead with the change or only the context the reader
actually lacks, and why any risk matters), check every claim it keeps against
the code, and follow that voice file.

For a range (default: the current change), the writer polishes its comments,
docs, and commit messages. Their reader knows the product but not this work.

Then a reviewer (`model_override: "mg:review_thorough"`) checks the result:
would its reader understand each piece on a first pass without reconstructing
context, does it follow `voice.md`, does it use the codebase's own terms, is
anything false, and what can be cut (background recaps, per-variant
enumerations, internal wiring/plumbing, file paths, module-qualified names,
commit commentary, automated test lists, unchanged-behavior notes, standard
language/format explanations)? Check whether any paragraph can be cut in half
without losing a surface change, critical caveat, or non-obvious why. Send its findings back to
the writer with `resume_from`. Stop when the reviewer has nothing material, or
after two rounds.

When you are the writer, or editing a small piece directly without subagents,
apply the writer rules above and [references/voice.md](references/voice.md).
