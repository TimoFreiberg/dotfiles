# Polytome Interactive Change Planner

Produce a self-contained interactive HTML artifact (`scratch/planner.html`)
derived from the canonical Markdown plan, and embed it in your message with
`<agent-embed src=".../planner.html" title="..." />` plus a 3-line summary (no
redundant prose). The canonical Markdown plan remains the source of truth for
`orchestrator` and reviewers.

## Goal

Help the operator internalize the shape of the change, spot misunderstandings
before code is written, and see how unresolved decisions ripple through the
system—not just restyle the Markdown plan.

## Structure & Scope Nudge

- **5–12 meaningful concepts (soft cap):** Organize the change into roughly
  5–12 concepts (components, flags, config keys, data types, endpoints, or
  migration phases) that the operator actually needs to hold in mind, with
  enough existing behavior to orient them.
  - If a change naturally exceeds ~12 concepts, nudge the operator by proposing
    a concrete split into two good, independently reviewable changes, while
    allowing them to override and keep it as one change.
- **Agent-chosen visual layout:** Pick the layout that best fits the underlying
  problem (swimlanes, state machine, rollout matrix, layered stack, etc.). Favor
  stable, readable CSS layouts over freeform force-directed graphs or
  drag-and-drop. Support both right-sidebar and maximized widths cleanly.
- **Concrete cards:** Give each concept a crisp `before -> after` delta, an
  optional ≤6-line snippet only where shape matters (schema, signature, config),
  and clickable `file://` links for relevant existing code. Reveal deeper
  implementation details on demand rather than dumping prose onto cards.
- **Explicit boundaries:** Surface invariants, non-goals, and assumptions. Mark
  any assumption not directly verified in code as `unverified`.

## Interactivity That Earns Its Place

- **Neighborhood focus:** Hide relationship arrows by default so the canvas
  stays legible. On hover or keyboard focus of a concept, dim unrelated cards
  and show only its dependency/constraint edges and why they exist.
- **Decision toggles with precomputed consequences:** Put genuine unresolved
  decisions (with stable IDs like `D1`, `D2`, concrete options, a recommended
  option with a one-line rationale, and an explicit unresolved state) directly
  on or alongside the concepts they affect. Precompute downstream consequences
  for each option so flipping a toggle immediately updates affected concepts,
  added/removed implementation steps, and invariants or contradictions—without
  an LLM round-trip.
- **Step highlighting:** Include the ordered implementation/commit steps so
  clicking a step highlights the concepts it touches.
- **Live plain-text `Decisions` summary for Point-and-Refer:** Mirror all
  current toggle selections, unresolved decisions, and scope notes as plain text
  inside a single `<pre>` element (without nested elements, since form controls
  do not reliably appear in `innerText`). The operator can Point-and-Refer that
  `<pre>` (and individual cards) to send structured decisions back to the
  composer.

## Polytome Sandbox Constraints

- Single self-contained HTML file: inline all CSS, JS, and data. No network
  requests, CDNs, external fonts, or `fetch()` (`connect-src 'none'`).
- Use `<html data-pt-theme>` and Polytome's injected theme CSS variables so both
  light and dark themes look native.
- Do not rely on `localStorage` or persistent client storage (the iframe has an
  opaque origin, so refreshing wipes unsent toggle state; note this unobtrusively
  near the `Decisions` summary).
- On regenerations after operator feedback, update the canonical Markdown plan
  first, then regenerate `planner.html` to match.
