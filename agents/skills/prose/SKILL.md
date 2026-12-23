---
name: prose
description: "Use when writing, editing, or making nontrivial human-facing prose read naturally (PR descriptions, review comments, ticket descriptions, briefs, docs, comments, or commit messages)."
---

## Writing and review

If you are the assigned writer or editor, perform only your role. For a
small direct edit or when delegation is unavailable, apply the guidance
yourself and disclose any requested independent review you couldn't run.

Use the `delegate` skill to launch a writer from `docs`. Give the writer the
draft or source material, the reader and purpose, what readers already know,
and absolute paths to this file and [references/voice.md](references/voice.md).
For PR descriptions, explicitly brief the writer to target a short,
high-level description following the length targets in `voice.md` (1–3
sentences by default; 2–3 short paragraphs for complex changes). Have the
writer return an optional chat-only `Left out:` line outside the draft body
listing 0–3 close-call topics (1–5 words each, no explanations; omit the line
when nothing qualifies) that the author might reasonably want restored
(caller-visible edge cases, caveats, or tradeoffs—never routine diff mechanics
or blockers/serious risks, which belong in the body). Never include `Left out:`
in the PR body, even when opening or updating a PR directly. If the author asks
to add a listed topic, add one sentence or clause without re-expanding the
rest. Otherwise leave length and style to the writer unless the caller
specified them. Apply “Reducing tensorprose” below, giving the relevant section
of `voice.md` precedence. Verify claims against the evidence.

For a range (default to the current change), polish changed comments, docs,
and commit messages for someone who knows the product but not this change.
For a writer-only pass, stop after the writer returns.

For independent review, launch a fresh worker from `prose_editor` via
`delegate`. Give only that worker the absolute path to
[references/editor.md](references/editor.md) as its role instructions.
Pass both style paths, the draft, reader, purpose, edit scope and evidence.
For a range, redirect `jj diff --git -r <range>` and
`jj log -r <range> -T description` directly into a scratch file without printing
to stdout (or use `quality-gate`'s `qg dump-range`) and pass its path.
Include any material the editor cannot read directly.

Check the editor's summary and limitations before relying on its findings.
Supply missing inputs if possible. Send actionable findings back to the
original writer and ask it to preserve facts, conditions and uncertainty.
Resume the same editor for a second pass if needed. Stop after two rounds
or a complete review with no material findings. Report any remaining gaps.

# Reducing tensorprose

Write for what the reader needs to understand, not for the shape of a familiar sentence. Apply the same standard to a first draft and to an edit. Respect the audience, genre, author's voice, and applicable house style.

## Give each paragraph a job

Know what the piece needs to accomplish. Order ideas so readers have the context they need when they need it. Give each paragraph a purpose: explain an idea, compare options, support a claim, or establish a qualification. Keep the points that serve that purpose together. Move a point if it starts a different job; don't split a paragraph just because it contains more than one supporting point.

Check what each paragraph adds. Cut openings that merely announce the next section and closings that only restate it. Use a transition to name a real relationship the reader might miss, not to imply a connection the evidence does not support. A delayed reveal or repeated point can earn its place when it serves the piece.

## Make the important relationship easy to see

- **Put the operative claim or action in the main clause.** Keep an essential condition close, but don't make the reader work through incidental framing before finding the point. Name the actor and clarify what pronouns refer to. If the source does not establish who acted, don't invent an actor.
- **Keep names stable and actions concrete.** Use the same term for the same thing; use separate terms for distinct things. Write “analyze the log” rather than “perform an analysis of the log.” Keep technical terms when a simpler substitute would change the meaning. Say what causes, enables, or measures what instead of treating the two as interchangeable.
- **Expose conditions and sequences.** Attach each condition to the action it controls. If a sentence hides multiple steps or alternatives, separate them or use a list. Keep ideas in one sentence when their relationship is clear and the connection matters.
- **Protect meaningful emphasis and modality.** Preserve distinctions such as must versus may, possible versus likely, and a general rule versus its exception. Remove empty qualifiers, not uncertainty or limits that change the claim. If a shorter version would lose a distinction, keep or restore that distinction.

Read a contrast for what it adds. “The service retries twice; it is not indifferent to failure” can end after “twice”: the rest supplies a verdict, not useful information. “The service retries twice, but delivery is not guaranteed” retains a necessary qualification if the reader might otherwise rely on delivery. Apply the same judgment to long sentences, parallel lists, emphatic openings, and punctuation. A construction is not a defect just because it resembles a common pattern.

## Check the result

Rewrite a tangled passage from its intended meaning, then reread its neighbors. Check that the result preserves facts, responsibility, sequence, conditions, attribution, and the author's degree of certainty. Keep accurate quotations, code, and technical distinctions intact. Flag an uncertainty the source cannot resolve rather than smoothing it over. Stop when the prose serves its purpose and the remaining changes would be matters of taste.
