---
name: plan-brief
description: "Use when scoping a task into a compact decision brief and executing without a multi-round pre-code plan-review loop."
---

# Plan Brief

## 1. Explore and settle decisions

Load and run `grill-me`.

If after `grill-me` you still cannot write a concrete verification check for
each acceptance criterion, say so and propose a short throwaway spike before
finalizing the brief rather than guessing on paper.

## 2. Check high-stakes conditions and decide brief review

Check whether any of these apply:

- **Irreversible or external blast radius** (`review-tiers: critical`:
  migrations, persisted/wire/public formats with external consumers, auth or
  trust boundaries, cross-deployment rollout compatibility).
- **Weak local oracle:** Core acceptance criteria cannot be exercised locally
  before release.
- **Multi-context interface lock:** Multiple repos, implementers, or sequential
  phases that must agree on a shared interface up front.
- **High decision coupling:** 4+ interacting human choices where picking A
  changes the options for B.

Decide now whether to run the single-round brief review (step 4):

- If any condition above applies: review is **required** (`<!-- brief-review: required -->`).
- Otherwise, roll a real coin in the shell to collect unbiased comparison data:
  `python3 -c 'import random; print("REVIEW" if random.random() < 0.5 else "SKIP")'`
  - On `REVIEW`: tag `<!-- brief-review: ran -->` once the review completes.
  - On `SKIP` (or if a read-only Plan Mode blocks shell execution without
    prompting—do not prompt the operator just to run the coin flip): tag
    `<!-- brief-review: skipped -->` and skip step 4.

## 3. Write the Decision Brief

Write a single Markdown file on disk **outside the repo working tree** (the
host's plan artifact file if backed by a filesystem path, otherwise a session
scratch or temp path). Target **≤40 lines** (up to ~60 lines when
`Risks & irreversibility` or a multi-repo interface contract requires it). The
brief is the contract for the implementer and `quality-gate` reviewer, not a
step-by-step edit script.

Include:

1. **Metadata header** (opening lines):
   - `Review level: <level>` (per `review-tiers`, usually `standard`).
   - `<!-- brief-review: required | ran | skipped -->`
2. **`Risks & irreversibility`** *(only when irreversibility, external blast
   radius, or weak-oracle verification risk applies)*: concrete blast radius,
   compatibility/rollout constraints, and mitigation.
3. **Goal & scope:** 1–3 lines on what changes, plus explicit **Non-goals /
   Approved deferrals** (with bounds on what execution may do meanwhile and
   must not decide). For multi-repo or multi-phase work, include the shared
   interface/boundary contract here.
4. **Human decisions:** One line per operator choice naming the rejected
   alternative(s) and why (`none` when empty). This carries operator authority
   for both the implementer and `quality-gate`.
5. **Acceptance criteria & checks:** Concrete observable outcomes, each naming
   its check (lasting test, one-off command/script, or human check).
6. **Invariants & hazards:** Observable boundaries and non-obvious traps found
   while exploring that runnable repo tests won't catch (omit file-by-file
   choreography, private helper signatures, and commit ordering unless rollout
   requires it).

## 4. Single-round brief review (when `required` or coin flip returned `REVIEW`)

Use the `delegate` skill to launch one reviewer from `review_standard` (at
`medium` effort, or `high` for `critical`, preferring a distinct model family
from this session when available) with the absolute path to
[references/reviewer.md](references/reviewer.md), the brief, the user's
request, and key files inspected.

Check the reviewer's `limitations` before accepting the result—do not treat an
incomplete review as passing (for a `required` review, retry or flag the gap to
the operator; for an optional coin-flip review, tag `skipped` if it could not
inspect the brief/repo). Tighten the brief in one pass for accepted findings
(prefer editing existing lines over adding bloat). Surface any advisory
`decisions_to_reconsider`, missing core test infrastructure, or finding that
would alter a consequential decision directly to the operator at step 5 rather
than looping or deciding unilaterally.

## 5. Approve and execute

Present the Decision Brief for operator approval. Once approved, load and run
`orchestrator` on the brief file directly in this session (`orchestrator`
already delegates to a fresh implementer subagent and runs `quality-gate`).
Only launch a fresh top-level thread via `t3_thread_launch` when the operator
explicitly asks for one (if context is heavy, ask first)—passing
`interactionMode: "default"`, no `workspaceStrategy` in `jj` repos, a `message`
directing it to load `orchestrator` on `<brief_path>`, and citing its verbatim
`link`.
