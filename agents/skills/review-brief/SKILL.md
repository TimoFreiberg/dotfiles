---
name: review-brief
description: "Use when the operator wants an annotated walkthrough to understand and sign off on a change they didn't write line by line (their own branch or someone else's PR); use pr-review when drafting pending GitHub PR review comments for an author."
---

Prepare the operator to sign off on a change. They don't read every line;
they need to know what they are approving, what deserves scrutiny, and what
the codebase will contain afterwards. Don't post comments, edit code, or give
a merge verdict.

Settle the scope first (PR URL, branch, or revset); ask if it's unclear.
Check out someone else's PR in a jj workspace per `jj-workspaces` so
references point at real code, and leave the workspace in place so editor
links stay valid while the operator reviews (regular workspace cleanup reaps
stale checkouts). Read the stated intent if there is one (PR description,
ticket, or plan). If `quality-gate` already completed in this session on the
exact final tree (with no subsequent code edits), skip dispatching
**Findings** and reuse the gate's unresolved findings, rebuttals, Maintainer
notes, and `reader-question` items, dispatching only the fresh **Brief**
writer. Otherwise, dispatch **Findings** and **Brief** in parallel with the
scope, checkout, and stated intent. Every worker must reconstruct what the
change does from the diff and checkout, treating the stated intent as claims
to check rather than facts. Separate what code and tests establish from what
is assumed or unverified; never imply that passing tests or reading the diff
proves safety.

- **Findings:** use the `delegate` skill with `review_standard`, count 2, `medium` effort, one
  per role. Correctness: does it do what it claims, is it wired up and
  reachable, would the tests fail if the behavior broke? Leanness: are we
  going galaxy-brained? Flag machinery, config, defensive code, and tests the
  change doesn't need. Each finding has `file:line`, quoted code, a severity
  (critical/high/medium/low), and a draft review comment the operator could
  post.
- **Brief:** written through the `prose` skill for a reader who knows the
  product but not this change, passing explicit length budgets below
  (overriding `prose`'s default length delegation). Returns provisional Orient
  copy, Hero Visual structure, Off-Path summary, and candidate design
  decisions/questions; the coordinator merges **Findings** into it.

## Synthesize into one 4-slot layout

The coordinator owns the merge: combine **Findings** and **Brief** by
underlying issue so each concern appears once, assign stable `Q1..Qn` IDs,
wire Hero pins, and show any reviewer disagreement inside the item (run a
quick `prose` polish on newly merged text if substantial). Keep the outer
layout consistent across sessions:

1. **Orient header (≤100 words):** one-sentence behavioral delta, intent
   match (`Yes / Partly / No`), severity counts, and a 3-cell strip naming
   what is verified, any rollout/decision constraint, and the largest
   unverified assumption.
2. **Adaptive Hero Visual (with clickable `Q`-pins):** visualize the change's
   most important shape. Default to a **runtime flow / causation path**
   (highlighting changed stages and edge/failure paths), or pick a better fit
   when flow isn't the story—e.g. a policy/flag matrix, wire-boundary
   pipeline, dependency/rollout gate board, or before/after responsibility
   map. Pin `Q1..Qn` directly onto the visual so clicking a pin opens that
   item below.
3. **Unified Sign-Off Queue & Inspector (normally ≤5 items; never drop
   critical/high):** merge decisions worth second-guessing (use severity
   `Decision`), sharp edges, findings, and ranked hunks into one risk-ordered
   `Q1..Qn` list (consequence × uncertainty). Each item has a severity
   (`Critical`, `High`, `Medium`, `Low`, or `Decision`), a textual evidence
   label (`Tested`, `Read in code`, `Unverified` / `Assumed`), exact
   `file:line`, annotated hunk (≤15 lines), the specific sign-off question,
   consequence if wrong, and a collapsed copyable draft PR comment.
4. **Off-Path & Coverage Strip:** changes outside the hero visual (docs,
   tests, new maintenance obligations, scope beyond stated intent) and what
   was skimmed or not executed.

## Rendering & links

Resolve `scripts/render_brief.py` relative to this skill's directory (run
`python3 <skill-dir>/scripts/render_brief.py --schema` for the JSON spec).
Save the `.json` spec alongside the generated `.html` outside the checkout so
follow-up edits can re-render cleanly.

- In T3 Code (`html_preview` / `html_render`): render with `--lavish`
  (standalone dark-mode theme vars, zero CDN dependency), save the `.html`
  outside the checkout, and present it inline via `html_preview` +
  `html_render`.
- In Antigravity Desktop (`generative_ui`, outside T3 Code): render with
  default flags (pure semantic theme vars, no `:root` overrides) and write the
  rendered `.html` using the native file-creation tool with `UserFacing: true`
  (do not write directly into the artifact directory via `-o`, which skips
  artifact metadata).
- In CLI / Polytoken (`lavish`): pass `--lavish` (standalone dark-mode theme
  vars, zero CDN dependency) and follow the `lavish` skill (`--no-open`,
  isolated scratch dir, `lavish-axi poll` loop) when installed, or print the
  local HTML path as a fallback.

Hero views support built-in `flow` and `table` specs as well as `kind: "html"`
for bespoke static HTML/SVG visuals (note: `<script>` tags inside `kind: "html"`
do not execute; wire pins with `data-select-item="Q1"`). Always place a
compact Markdown index underneath with matching `Q1..Qn` IDs and clickable
`file:///abs/path#L1-L2` links into the editor.

Use annotations to clarify the report, never to change reviewed code or post
comments. For requests like “Q2: why?” or “show callers”, inspect the
checkout, update the `.json` spec with evidence, and re-render in place.
Offer `review-quiz` for any part the operator wants to understand themselves.
