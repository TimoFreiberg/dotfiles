---
name: plan-brief
description: "Lean alternative to plan-task: settle human decisions via grill-me, write a compact decision brief, and execute via orchestrator without a pre-code plan-review loop."
---

# Plan Brief

Lean planning workflow for standard tasks: explore the codebase, settle human
decisions with `grill-me`, write a compact Decision Brief, get a quick
approval, and execute with `orchestrator` in the same session (no pre-code
plan-review loop, no HTML artifacts, no mandatory fresh top-level thread).

## 1. Check for escalation triggers

Before proceeding with the lean path, check if any of these hold:

- **Irreversible or external blast radius** (`review-tiers: critical`:
  migrations, persisted/wire/public formats with external consumers, auth or
  trust boundaries, cross-deployment rollout compatibility).
- **Weak local oracle:** Core acceptance criteria cannot be exercised locally
  before release.
- **Multi-context fan-out:** Multiple repos, implementers, or sequential phases
  that must lock an interface up front.
- **High decision coupling:** 4+ interacting human choices where picking A
  changes the options for B.

If any trigger applies, flag it concisely and ask the operator whether to
switch to `plan-task` instead.

## 2. Explore and settle decisions

Run `grill-me`: resolve codebase facts yourself (or via a research subagent)
and ask only about unresolved human decisions, boundaries, and concrete
distinguishing inputs. Skip the interview when the brief and code already
settle the task, but still confirm stated assumptions and scope boundaries.

If after `grill-me` you still cannot write a concrete verification check for
each acceptance criterion, say so and propose a short throwaway spike before
planning rather than guessing on paper.

## 3. Write the Decision Brief (≤40 lines)

Write the brief into the host's plan artifact if one exists; otherwise write a
single Markdown file (e.g. in the session's scratch/plans dir) and present it
for a quick thumbs-up. Keep the entire brief **≤40 lines**—it is the contract
for the implementer and `quality-gate` reviewer, not a step-by-step edit script.

Include only:

1. **Directive** (opening line):
   `Execute with the orchestrator skill (review level: <level>).`
   (Choose `<level>` per `review-tiers`, usually `standard`.)
2. **Goal & scope:** 1–3 lines on what changes, plus explicit **Non-goals /
   Approved deferrals** (with bounds on what execution may do meanwhile and
   must not decide).
3. **Human decisions:** One line per operator choice naming the rejected
   alternative(s) and why (`none` when empty). This carries operator authority
   for both the implementer and `quality-gate`.
4. **Acceptance criteria & checks:** Concrete observable outcomes, each naming
   its check (lasting test, one-off command/script, or human check).
5. **Invariants & hazards:** Observable boundaries and non-obvious traps found
   while exploring that runnable repo tests won't catch (omit file-by-file
   choreography, private helper signatures, and commit ordering unless rollout
   requires it).

Do not run a pre-code plan-reviewer subagent, do not generate HTML artifacts,
and do not split into a separate approval brief + spec.

## 4. Execute after approval

Once the operator approves the Decision Brief, load and run `orchestrator` on
the brief file directly in this session (`orchestrator` already delegates to a
fresh implementer subagent and runs `quality-gate`). Only launch a fresh
top-level thread via `t3_thread_launch` if the operator asks for one or this
session's context is already heavy.
