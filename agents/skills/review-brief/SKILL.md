---
name: review-brief
description: "Use when the operator wants an annotated walkthrough to understand and sign off on a change they didn't write line by line (their own branch or someone else's PR); use pr-review when drafting pending GitHub PR review comments for an author."
---

Prepare the operator to sign off on a change. They don't read every line;
they need to know what they are approving and what the codebase will contain
afterwards. Don't post comments, edit code, or give a merge verdict.

Settle the scope first (PR URL, branch, or revset); ask if it's unclear.
Check out someone else's PR in a jj workspace per `jj-workspaces` so
references point at real code, and remove the workspace when done. Read the
stated intent if there is one (PR description, ticket, or plan). If
`quality-gate` already completed in this session on the exact final tree (with
no subsequent code edits), skip dispatching **Findings** and reuse the gate's
unresolved findings, rebuttals, Maintainer notes, and `reader-question` items,
dispatching only the fresh **Brief** writer. Otherwise, dispatch **Findings**
and **Brief** in parallel with the scope, checkout, and stated intent. Every
worker must reconstruct what the change does from the diff and checkout,
treating the stated intent as claims to check rather than facts. Separate
what code and tests establish from what is assumed or unverified; never
imply that passing tests or reading the diff proves safety.

- **Findings:** use the `delegate` skill with `review_thorough`, count 2, one
  per role. Correctness: does it do what it claims, is it wired up and
  reachable, would the tests fail if the behavior broke? Leanness: are we
  going galaxy-brained? Flag machinery, config, defensive code, and tests the
  change doesn't need. Each finding has `file:line`, quoted code, a severity
  (critical/high/medium/low), and a draft review comment the operator could
  post.
- **Brief:** written through the `prose` skill for a reader who knows the
  product but not this change. Skip any section with nothing to say.
  1. Worth second-guessing: 0 to 3 decision cards (one card per choice) naming
     what was chosen, rejected alternatives from `Human decisions`, any simpler
     post-implementation option, reversal cost, exact `file:line`, and a short
     exhibit (before/after caller or failure table) when helpful.
  2. What the change does, and where it conflicts with the stated intent.
  3. What the codebase now contains: new structure and flow, the
     assumptions it makes, and what someone will have to maintain.
  4. Sharp edges: surprises, new failure modes, behavior that changed
     silently.
  5. Anything beyond the stated intent.
  6. The few hunks worth reading yourself, ranked, each with the specific
     question the operator should answer from it (plus any open sign-off
     question not tied to a hunk).

Before presenting, note in the brief where a finding contradicts it or raises
a sign-off question. Present the brief first, then findings by severity, with
source references, quoted code and draft review comments. Default to an
interactive HTML artifact with tabbed or collapsible sections (one clear thing
at once) using the host's native HTML surface (inline/side-pane HTML via
`generative_ui` in Antigravity, or `lavish` in CLI/Polytoken). When the HTML
surface sandboxes `file://` links, place the ranked hunks list right underneath
in Markdown with clickable `file:///abs/path#L1-L2` links into the editor.
Keep any generated files outside the checkout so they survive workspace cleanup.

Use annotations to clarify the report, never to change reviewed code or post
comments. For requests like “why?” or “show callers”, inspect the checkout
and update the report in place with evidence. Resume the writer if available.
Repeat prose review only for substantial additions. Offer `review-quiz` for
any part the operator wants to understand themselves.
