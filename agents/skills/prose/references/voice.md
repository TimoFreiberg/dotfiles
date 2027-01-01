# Preferred voice

All examples below are invented.

## Overall

Practical and direct, about the change at hand. Explain the concrete cause and
consequence, not the value of the change. Confidence tracks evidence: use
"should", "might", or "probably" when the outcome isn't verified, and say what
a fix doesn't cover when a reader would otherwise assume it does (not
neighboring mechanisms with their own settings). Never invent certainty, test
results, or follow-ups, and don't claim "I tested" for checks you didn't run
yourself.

Contractions, "we", and parentheses (for caveats and qualifiers) are normal.
Except in PR descriptions, length follows the content: a detailed causal chain
or caveat is worth the words, and a one-line subject with no body is fine for a
trivial change. Stop when the useful information ends; no wrap-up.

Cut context the reader already has, how a result was found, and reassurance.

Know what the reader can already see. A code comment sits next to the code, a
commit message next to its diff, a review comment next to the author's own
code. Don't restate that. Spend the words on what they can't see from there:
why, the condition that triggers it, the consequence.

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

**Default to 1–3 sentences (15–70 words), even for several hundred lines.** For
a complex change with several behavior changes or a rollout risk, aim for 2–3
short paragraphs (~100–160 words). Diff size alone doesn't earn more prose;
only go longer when a PR genuinely bundles multiple independent surface changes
(e.g. a set of distinct user-facing flags or standalone fixes) or complex
rollout constraints. If over target, delete whole points rather than
compressing sentences.

Write for a teammate reading the diff. Open directly on what changes (or a
one-sentence problem/ticket link when needed). Use plain paragraphs: no headings,
no `Notes for reviewers` section, and no bullet lists unless the PR bundles
genuinely separate standalone changes or a required template demands it. Delete
template sections that don't apply.

- **Include:** caller- or operator-visible behavior changes, surprising
  defaults or special values, critical caveats, and blockers/release holds
  (first). Mention testing only when reviewers can't see it (perf runs, manual
  checks, canaries).
- **Leave in the diff or code comments:** internal wiring, arithmetic/clamping
  formulas, file paths, symbol/variant enumerations, automated test lists,
  commit structure (unless a noisy generated/temp commit should be skipped),
  standard language/wire mechanics, unchanged behavior, and reassurance. State
  each fact once.
- **Questions, not defenses:** ask a direct question inline only when a choice
  is genuinely open to feedback ("I went with X instead of Y, lmk if you'd
  prefer Y"). Omit settled design choices; don't defend them in the PR body
  unless the operator explicitly selected a decision to highlight and contrast
  against its rejected alternative.

> Load the widget index once at startup instead of on every request. This cut
> startup time by about 15% in my test (probably less with a small store).
>
> I left the old cleanup path in place for now. Should we remove it in a
> separate PR?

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
