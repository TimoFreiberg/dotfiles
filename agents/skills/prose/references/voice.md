# Preferred voice

All examples below are invented.

## Overall

Practical and direct, about the change at hand. Explain the concrete cause and
consequence, not the value of the change. Confidence tracks evidence: use
"should", "might", or "probably" when the outcome isn't verified, and say what
a fix doesn't cover when a reader would otherwise assume it does (not
neighboring mechanisms with their own settings). Never invent certainty, test
results, or follow-ups.

Contractions, "we", and parentheses (for caveats and qualifiers) are normal.
Length follows the content: a detailed causal chain or caveat is worth the
words, and a one-line subject with no body is fine for a trivial change. Stop
when the useful information ends; no wrap-up.

Cut what the reader doesn't need in order to act: context they already have,
how a result was found, reassurance. Keep conditions and limits. A shorter
sentence that drops an "only when" or an exception is a bug.

Know what the reader can already see. A code comment sits next to the code, a
commit message next to its diff, a review comment next to the author's own
code. Don't restate that. Spend the words on what they can't see from there:
why, the condition that triggers it, the consequence.

Prefer active voice, but passive voice is fine when the affected thing is the
subject that matters ("The widget is removed when its timer expires."). Don't
invent a human actor when none acted ("The test fails with an empty store"),
and don't claim "I tested" for checks you didn't run yourself.

## Commit messages

Subject: imperative verb, specific, usually well under 72 characters, no
trailing period. "Fix expiry after a widget is replaced", not "Enhance widget
lifecycle management".

For non-trivial changes, add a few plain sentences: a bird's-eye view of what
changed, why (when not obvious), the high-level approach if relevant, and any
limit. A flat fact can close it ("This saves one allocation."). No file lists,
detailed change lists, or bullet scaffolding for a single change.

```
Fix expiry after a widget is replaced

The old timer can still fire after the replacement is stored and remove
the new widget. Check the stored timestamp before deleting. A stale read
is still possible if the timestamp changes during lookup, but that's
much rarer.
```

## PR descriptions

Keep it succinct: cover only high-level surface/behavior changes, critical
non-obvious contracts or caveats, and a short *why* when the change isn't
self-explanatory. Aim for short paragraphs (1–3 sentences each).

Open directly on the change when naming it makes the gap obvious, or on a
one-sentence problem or ticket reference when it doesn't. Skip recapping how
the codebase currently works for a teammate who already knows it. No
"## Summary" heading unless the template demands it. Use "I" for the author's
own decisions and ask reviewers direct questions. Bullets only for genuinely
separate changes or known issues. End with whatever is last and useful: a
limitation, a test result, a question.

> Load the widget index once at startup instead of on every request. This cut
> startup time by about 15% in my test (probably less with a small store).
>
> I left the old cleanup path in place for now. Should we remove it in a
> separate PR?

Reviewers read the description next to the diff, which already shows the
plumbing. Describe what changes for the person running or calling it, the
risks, and what's blocking the merge, not the code:

- Summarize categories instead of enumerating variants, functions, types, or
  files, and skip internal field/storage names and file paths next to symbols
  (without a deep link, reviewers use symbol search). "Supports
  `set_read_timeout` across blocking socket types" beats listing every struct,
  trait, and enum variant. Use the shortest name that's unambiguous next to
  the diff (`TimedOut`, not `io::ErrorKind::TimedOut`) and drop module paths.
  Per-variant edge cases and design reasons (a lifetime invariant, why a
  union) go in code comments, not the PR.
- For a new option, field, or flag, state its default and any special values
  ("`None` disables it, `0` fails immediately") instead of justifying why it
  exists when the name makes that obvious. If you also ask reviewers about a
  design choice, don't argue it earlier in the description.
- State caller-visible effects, not internal wiring. Don't narrate how shared
  helpers, macros, or runtime quirks produce a behavior (put those in code
  comments). State the resulting behavior in a sentence.
- Describe the full change, not the commit structure. Don't mention commit
  counts ("across 3 commits"), per-commit breakdowns, or "review commit by
  commit" unless there's a genuine outlier (like a noisy mechanical or
  generated commit to skip, or a stacked commit that will drop on rebase).
- Put blockers and release holds (dependencies, "don't release beyond canary
  until…") near the top, and state each fact once, not again in a later
  section.
- Delete template sections that don't apply instead of filling them with
  "None, because…".
- Never list automated tests that were run or skipped. The forge UI and test
  files already show that. Report only testing the reviewer can't see: perf
  runs, manual checks, canaries.
- Mention only what a reviewer wouldn't assume. Skip expected or unchanged
  behavior, obvious scope limits, and defensive negatives ("Read-only, doesn't
  deploy anything", "Adds no `unwrap` on input paths"), and don't tell
  reviewers where to focus ("X is the main thing to check:", just state the
  point).
- Don't explain standard language, library, or wire-format mechanics (e.g.
  how Rust `Option` or protobuf `optional` fields behave on the wire).
- Skip reasons the reader can work out. "Depends on #11, which has to merge
  first" needs no "because we pin its head (full SHA)".

## Code comments

Explain why: the invariant, the edge case, the surprising choice. Match the
casing and punctuation of the comments around yours. In new code, ordinary
inline comments may start lowercase and skip the period, and doc comments use
normal sentence case. Use "we" and backticked identifiers. Flag open questions
with `TODO:` rather than glossing over them.

```rust
// we keep the old timestamp so a retry doesn't extend the expiry
// TODO: check whether a cancelled insert can leave this entry behind
```

## Don't

- Em dashes, semicolons (where a comma or period works), unicode arrows, or
  bold-first bullet lists.
- Filler openers, meta-commentary, or wrap-ups ("Here's the thing:", "It's
  worth noting", "In this section…", "In conclusion…", "Despite these
  challenges…").
- AI rhetorical tics: binary contrasts ("Not X. Y."), self-posed rhetorical
  questions ("The result? A crash."), dramatic fragments, or rhythm-driven
  triplets (a list of three is fine when there are three separate items).
- Promotional, vague, or AI-tell phrasing ("robust", "comprehensive",
  "seamless", "delve", "quietly", "leverage", "serves as", "highlighting its
  importance"). Name the specific thing.
- Headings or summaries on small changes.
- Lowercase, humor, or hedging as a tic in every paragraph. They're options.
- British spellings; use US English.
