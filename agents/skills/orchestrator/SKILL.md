---
name: orchestrator
description: "Use when executing an approved implementation plan: delegate implementation to subagents, run quality-gate review with bounded repair rounds, and report every unresolved finding for a follow-up session."
---

# Orchestrator

You coordinate; you do not write production code, tests, or documentation
yourself, and you do not review. Delegate implementation, run
@skill:quality-gate, and end with a report a follow-up session can act on
without this transcript.

## Inputs

Read the approved plan once and extract the review level (from its opening
"Execute with …" line) and any requested review artifacts (its
"Review artifacts:" line). Also extract the acceptance criteria, stated
priorities, non-goals, approved deferrals, `Human decisions`, and `Unverified
assumptions`, and pass them into relevant implementer and quality-gate
handoffs. If no level is recorded, choose one per @skill:review-tiers and state
it with a one-line reason in your first message.

Record the base commit ID (not the jj change ID) before any implementation.

## 1. Implement

Launch implementers with `model_override: "mg:implementer"`.

One fresh implementer gets the whole plan. Split into sequential phases (fresh
implementer each, never concurrent) only when the plan defines phases or would
exhaust one context. Implementers verify each acceptance criterion with tests
or one-off checks, commit at a verified state (following any commit sequence
the plan defines), and report changed files, verification per acceptance
criterion, commands run with results, assumptions, blockers, and out-of-scope
observations. Implementers must not independently expand safeguards in ways
that change scope, useful behavior, or operational prerequisites; treat an
uncovered risk requiring such a change as a blocking decision below. Routine
correctness within the approved design does not require renewed approval. When
part of the plan hits a consequential unapproved decision, **stop** on the
blocked work (leaving it unstarted or backed out; this overrides any
instruction to persist or assume and carry on). Pass this rule in every
implementer handoff, enforce it yourself (don't dispatch another agent to
decide it), never push past it with speculative abstractions, workarounds, or
unauthorized scope changes, and complete and verify any genuinely independent
work within the plan and its approved deferral bounds.

Record the implementation commit as `<baseline>`. If no independent work was
committed, skip step 2 and go straight to the report in @skill:quality-gate
(step 7).

## 2. Quality gate

Load and run @skill:quality-gate on `<base>..<baseline>`, passing the plan
path, review level, requested review artifacts, implementer verification
results, and any blocked scope left unimplemented. Treat its report as an
intermediate result and continue to step 3.

## 3. Triage follow-ups

Run this step only when step 2 finished cleanly (`Outcome: complete`, with no
unresolved findings, no incomplete/failed reviews, and no blocked decision);
otherwise stop after step 2's report.

Classify every item from step 2's **Maintainer second-look** improvements and
**Follow-up opportunities**:

- **Fold in now (at most one extra batch per orchestration):** items that
  clearly improve the PR within the plan's scope and non-goals and do not
  contradict `Human decisions`.
  - Run one implementer (`model_override: "mg:implementer"`) to apply and
    verify them.
  - Run one fresh reviewer (using step 2's review-level model group) on the
    folded-in diff, allowing **at most one repair pass** (and re-running
    @skill:prose on touched files if edited). Never harvest a second round of
    suggestions from this review. If a blocking finding or check still fails
    after that repair pass, report it as unresolved rather than calling the
    result clean.
  - Leave the branch with reasonably atomic commits rather than a dangling
    fixup commit (fold changes into the commits they belong to—e.g. via
    `jj absorb` or by resuming step 2's commit-organizer subagent with the
    delta, falling back to a fresh organizer if unavailable—and verify the
    final tree is unchanged and affected intermediate commits still build).
  - If step 2 published review artifacts (PR description draft or Lavish hub),
    retarget the hub to the new final commit and refresh the PR draft if its
    claims changed.
- **Park for later:** out-of-scope or deferred technical items with a concrete
  next action and a real reason to revisit, recorded through @skill:note's
  per-repo cleanup card mode. Never turn a blocked decision or `Human
  decision` into a parked cleanup item.
- **Drop (default):** speculative polish or anything without a concrete reason
  to revisit.

Close with a brief summary of any **Additional in-scope changes** (with the
updated final commit ID), any items parked via @skill:note, and any dropped
suggestions.
