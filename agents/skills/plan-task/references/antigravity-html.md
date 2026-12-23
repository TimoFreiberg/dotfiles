# Antigravity HTML Plan Review Surface

Generate a standalone side-pane `.html` artifact (via `generative_ui` for
Tailwind CSS, CSP, and semantic theme variables; `UserFacing: true`,
`RequestFeedback: false`; never `<agent-embed>`, and never add fake approval
buttons). The canonical Markdown plan (`implementation_plan.md`) remains the
single source of truth for `orchestrator` and reviewers.

## Lifecycle & Comment Loop

- Generate the HTML only **after** the Markdown plan review loop converges.
- When the operator comments on the HTML, update the canonical Markdown plan
  first, then regenerate the HTML to match.
- On regenerations after comments, include a compact **Changed since last
  review** strip at the top linking to modified items, with inline changed
  markers, so the operator does not have to re-read unchanged sections.

## Page Order & Interactive Explorer

Optimize the surface for **finding reasons to disagree**, not passive reading.

### Tab 1 (Default)
1. **Authorization strip** (2–3 lines): outcome sentence, scope/review tier, and
   material tradeoffs or decisions needing operator attention.
2. **Interactive behavior explorer** (immediately below, above the fold): build
   one whenever changing an input produces a *different plan-relevant outcome*
   (state × event, timing/retry windows, verdict/precedence matrix, before/after,
   failure injection, rollout/rollback).
   - Default to the **highest-risk or most surprising case**, not a happy path.
   - Include **minimal-pair presets** (two scenarios differing in one input that
     flips the outcome) and at least one boundary/surprising preset.
   - Show the **governing plan rule** beside each readout and mark illustrative
     numbers as such.
   - **Every explorer outcome must trace to the Markdown.** If building the
     widget reveals an unspecified edge case, fix the Markdown first.
   - **No fake interactivity** (accordions or commit-highlight steppers
     pretending to be simulations). When nothing is playable, use a static
     before/after and do not apologize for it in the UI.
3. **Approval items & decisions** below:
   - Visually elevate **unapproved agent assumptions/defaults** above settled
     `Human decisions` (never style agent defaults as pre-approved).
   - Frame approval items by **consequence & irreversibility** (*what you're
     accepting → what happens if wrong → reversal cost*), ordered most
     irreversible first.

### Remaining Tabs
Group remaining detail cleanly (e.g., Contract/Behavior, Delivery & Hazards,
Verification), omitting empty tabs. Provide an **Expand all** toggle (or
`hidden="until-found"`) so `Ctrl+F` finds text across collapsed sections.

## Readability, Chunking & Internals

- **Typography & chrome:** body prose `14–15px` (`text-sm`, ~`1.5` line height,
  `65–75ch` max measure); reserve `12px` (`text-xs`) for badges and metadata.
  Flatten nested card-inside-card borders (prefer hairline dividers). Include
  keyboard tab navigation (`aria-controls`) and `aria-live="polite"` on explorer
  readouts.
- **Acceptance criteria = stacked cards**, never a prose-beside-command table:
  full-width plain-language behavior on top, check-type pill + monospace command
  stacked underneath (wrapped/scrollable in its own box; collapsed if >2 lines).
  Reserve `<table>` for short comparable cells (~≤8 words each).
- **Chunking thresholds:**
  - **1–5 items:** render flat and **expanded by default** (including small
    plans' Deferrals + Non-Goals when combined ≤5).
  - **6+ items:** split into topical `<details>` subgroups of 2–5 with **1 group
    open by default** (highest-risk first) and bare right-aligned count badges.
    Name collapsed groups with **information scent** (what you'd miss if you
    skip them, e.g., *"Resource limits: CPU cap, cooldown, IPv6"*, not
    *"Safety"*).
  - **Never collapse** unresolved decisions or approval-blocking/irreversible
    hazards.
- **Unmentioned internals:** if a symbol, struct, or mechanism appeared in
  neither the request nor the planning interview, the visible sentence must make
  sense with it deleted. Put the symbol, mechanism, and file reference in a
  collapsed `<details>` titled with a specific question or topic (not generic
  *"Technical details"*).
- **Stable short IDs** (`D1`, `A2`, `H3`, `AC-4`): assign to decisions,
  assumptions, hazards, commits, and acceptance criteria and preserve across
  regenerations so comments stay anchored.

## Zero UI Meta-Narration

Never include text describing the UI itself: no counts in section headings
(*"(9 Human Decisions)"*), no layout explanations (*"Chunked into 3 groups · 1
open by default"*), no workflow instructions (*"Comment directly here to revise
the plan"*), and no subtitles explaining why a section exists. Bare
right-aligned numeric count badges on `<details>` headers are fine.
