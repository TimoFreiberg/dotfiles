# HTML Plan Review Checker

Run one fast, read-only pass over the generated HTML review artifact before
presenting it to the operator. Do not re-read the repository; inspect only the
canonical Markdown plan, the generated `.html` file, and
[antigravity-html.md](antigravity-html.md).

## Checks

1. **Two-way fidelity:**
   - Every obligation, hazard, `Human decision`, approved deferral, non-goal,
     commit, and acceptance criterion in the Markdown plan appears faithfully in
     the HTML.
   - Every claim in the HTML and every interactive explorer preset/outcome
     traces directly to the Markdown plan. Flag any invented edge-case behavior
     or rule reordering in widget JS.
2. **Zero UI meta-narration:**
   - Flag any copy about the page rather than the plan: item counts in headings,
     grouping/collapse explanations, commenting/approval instructions, or
     section-purpose subtitles. (Bare right-aligned count badges on `<details>`
     headers are allowed.)
3. **Typography, layout & disclosure:**
   - Flag body prose smaller than `14px`, prose columns narrower than ~`45ch`,
     or prose placed beside monospace commands in a table instead of stacked
     cards.
   - Flag flat lists of 6+ items that should be chunked, collapsed approval
     blockers or irreversible hazards, vague collapsed group titles lacking
     scent, and unmentioned internals exposed inline without a plain-language
     lead.
   - Verify stable short IDs (`D1`, `AC-1`, etc.) and (on regenerations) a
     changed-since-last-review indicator.
4. **Interactive widget sanity (when present):**
   - Verify controls mutate plan-relevant state (flag fake steppers or
     accordions).
   - Check that the default state and at least one preset test a surprising or
     boundary case, and that the governing plan rule is shown beside the output.

## Output

Return:

- `summary`: one short sentence on readiness.
- `findings`: list of `{severity, category, location, detail, suggested_fix}`
  (empty list if none).
- `limitations`: note explicitly if rendered visual inspection at desktop
  side-pane width and ~360px mobile width could not be performed.

The plan author fixes findings without a second review round unless a fidelity
finding required changing widget logic or contract claims.
