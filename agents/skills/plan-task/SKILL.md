---
name: plan-task
description: "Use when writing an implementation plan for a task."
---

Follow this order: interview first, draft the plan, run the plan review loop,
and only then present the plan for operator approval. Resolve or explicitly
defer every open question before approval so approval never covers undecided
scope. After approval, hand off to `orchestrator` for execution: in T3 Code,
launch a fresh top-level thread via `t3_thread_launch` (with a concise `title`
like `Impl: <task>`, `interactionMode: "default"`, no `workspaceStrategy` in
`jj` repos, and `message` directing it to load `orchestrator` on `<plan_path>`
at review level `<level>`) and cite its verbatim `link`; elsewhere, load
`orchestrator` directly. Do not implement or review code in the planning
session.

Check for open decisions, hidden assumptions, or a cheaper change on another
system with `grill-me` before drafting the plan. Skip the interview when the
brief and code already settle it, but still confirm the boundary and stated
assumptions. In-scope work that isn't planned needs an operator-approved
deferral with bounds: what execution may do meanwhile and what it must not
decide.

If the host provides a plan artifact or template, write into it instead of
creating a second document or competing headings. Choose a review level per the
`review-tiers` skill and include the directive "Execute with the `orchestrator`
skill (review level: <level>)." near the top of the plan (opening line when the
template allows it). Ensure the plan opens with a compact **Approval brief** (≤40 lines) separating
what needs the operator's attention (production changes, customer-visible
shifts, operator duties, unconfirmed agent defaults, authorization boundary)
from already-decided choices, with the full execution spec below. Ensure the
plan contains:

- Acceptance criteria, naming how each will be checked (lasting test, one-off
  command or script, or human check).
- Invariants (stated as observable boundaries, never internal detection
  heuristics or error-shape checks) and an independently reviewable commit
  sequence for meaningful changes.
- Approved deferrals (with bounds) and stated priorities so implementers and
  reviewers preserve them. Ask when competing priorities would materially
  change the approach.
- A short `Human decisions` section (`none` when empty) listing choices the
  operator explicitly made or confirmed, distinct from open review items, so
  downstream passes know what carries operator authority. Actively help the
  operator capture one line per choice naming the rejected alternative(s) and
  why, so downstream reviewers and any PR tradeoffs the operator chooses to
  highlight have the context without reverse-engineering it.
- Non-obvious integration constraints and hazards found while exploring the
  codebase.

Plan the simplest correct design that serves the task's goals, including the
operator's stated ambition, operational constraints, and cheap human
verification. Focus the plan on the behavioral contract: goal and scope, public
interfaces and wire/format boundaries, observable failure and edge-case
behavior (prefer compact state/failure tables or caller before/after snippets
over prose), invariants, acceptance criteria with concrete checks, commit
sequence, non-goals, approved deferrals, `Human decisions`, and non-obvious
integration constraints. Include an implementation constraint only if a
competent implementer doing it differently would violate a requirement, miss a
trap that runnable repo tests won't catch (such as lifecycle ordering,
cache/hash salting, or restart state wipes), or force cross-component rework.
Omit function-by-function choreography, private helper signatures, and
compiler-discoverable mechanical edit lists.
Prefer changes whose correctness a human can establish easily,
which does not mean minimizing diff size. Complexity must earn its place
through a requirement, a concrete risk, or a simplification. Prefer what the
codebase and its dependencies already provide. Respect real trust boundaries
and secret handling. Surface safeguards that materially restrict useful
behavior or introduce operational prerequisites in the plan's summary, with
their tradeoffs, before approval, and clarify whether the tool or its operator
is responsible for them.

Distinguish lasting regression coverage from one-off verification that the
change was carried out. Commit tests that protect meaningful behavior, and
prefer extending an existing test with a new assertion over duplicating setup
in a new test. Prefer standalone commands or temporary scripts outside the
committed deliverable for change-specific verification. If temporary tests are
added to the repository, identify them in the plan and remove them after
review, then verify the final deliverable with the retained checks.

If the host provides a built-in plan reviewer that accepts extra instructions
and can read [references/reviewer.md](references/reviewer.md), pass it the
absolute path to that file instead of running a second reviewer. Otherwise, use
the `delegate` skill to launch a plan reviewer from `review_standard` (at
`medium` effort, or `high` when the plan's review level is `critical`) with the
absolute path to [references/reviewer.md](references/reviewer.md), the plan,
the user's request, and key files inspected.

Check the reviewer's `limitations` before accepting the result. Resolve
material gaps or raise them with the operator; an incomplete review is not a
pass. Accept findings that close a real requirements or verification gap,
address a concrete risk, or simplify the implementation. Rebut the rest briefly
with evidence. Do not add machinery merely to satisfy a review finding. If a
finding flags missing test infrastructure for a core behavior, ask the operator
whether to accept the risk, cut scope, build the infrastructure in this plan,
or spin it off, and record their choice under `Human decisions`.

Fix accepted findings by tightening existing text before adding more. Surface
any advisory `decisions_to_reconsider` items from the reviewer directly to the
operator before approval without letting them trigger silent plan churn. Re-run
the reviewer after any round that fixed a critical or high finding, giving
later rounds only the plan diff, earlier findings, and rebuttals. At the
level's round cap, or when findings go in circles, ask the operator. A fix that
changes a consequential decision goes back to the operator too.

In Antigravity Desktop or T3 Code, for every non-trivial plan, after the
Markdown plan review converges, read
[references/antigravity-html.md](references/antigravity-html.md) and produce a
standalone HTML review artifact derived from the canonical Markdown plan, then
verify it with one fast pass using
[references/html-reviewer.md](references/html-reviewer.md). In T3 Code, use
standalone CSS (no `generative_ui` theme vars) and present it inline via
`html_preview` + `html_render`. When the operator comments on the HTML, update
the canonical Markdown plan first, then regenerate the HTML to match.

In Polytome, for non-trivial plans (especially changes with ~5+ concepts or
interacting decisions), read
[references/polytome-planner.md](references/polytome-planner.md) and produce a
self-contained interactive change planner (`scratch/planner.html`, embedded via
`<agent-embed>`) derived from the canonical Markdown plan. You may generate it
either after the Markdown plan review converges or earlier during planning when
interacting decisions need visual exploration. When the operator returns
decisions or comments from the planner, update the canonical Markdown plan
first, then regenerate the HTML to match.
