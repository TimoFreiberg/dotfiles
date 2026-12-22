---
name: quality-gate
description: "Reviews a local jj change range and fixes findings to ensure high quality (use pr-review for external GitHub PRs)."
---

# Quality Gate

Run a strictly linear review, repair, cleanup, finalization, and prose pipeline on a local `jj` change range, ending with a report a follow-up session can act on without this transcript. You coordinate; you do not review diffs or edit production code yourself.

## Tier Matrix

Choose the review level per `review-tiers` (if omitted, choose one and state a one-line reason in your first message):

| Tier | Round 1 | Max rounds | Cold PR | Prose |
|---|---|---|---|---|
| `routine` | 1 combined (`review_routine`: `correctness.md` + `maintainer.md`) | 2 | Skip | Writer (`docs`) |
| `thorough` | 2 Correctness (`review_thorough --count 2`) + 1 Maintainer (`review_maintainer`) | 4 | Always | Writer + Editor (`prose_editor`) |
| `critical` | All Correctness (`review_critical --all`) + 1 Maintainer (`review_maintainer`) | 4 | Always | Writer + Editor (`prose_editor`) |

## Inputs & Helper Script

- **Workspace:** absolute path to the task workspace (pass `-R <workspace>` to every `<skill_dir>/qg` and `jj` command, and include the workspace path in every subagent handoff so workers never touch `default@` or create nested workspaces).
- **Range:** `<base>..<baseline>` using full commit IDs (not `jj` change IDs). Run `<skill_dir>/qg check -R <workspace> <base> <baseline>` up front to confirm commit IDs, clean empty `@`, zero conflicts, and linear history.
- **Plan (optional):** extract acceptance criteria, stated priorities, non-goals, approved deferrals, `Human decisions`, and any planned commit sequence. Without a plan, judge against commit messages and stated intent and note that no plan was provided.
- **Blocked scope (optional):** any planned work left unimplemented.
- **Delegation:** use the `delegate` skill. Pass role briefs in `<skill_dir>/references/` by absolute path verbatim instead of paraphrasing them. Record every worker's handle and role.

## 1. Review & Repair

Dispatch Round 1 in parallel per the Tier Matrix, enforcing per-role input boundaries:
- **Correctness** (`references/correctness.md`): receives `<base>..<baseline>`, blocked scope, and the **plan's contract** (acceptance criteria, invariants, non-goals, approved deferrals, and `Human decisions`—or stated intent when no plan exists), **not** the full plan path or internal implementation details, so reviewers verify behavior rather than anchoring to the implementation sketch.
- **Maintainer & leanness** (`references/maintainer.md`): receives repo access, `<base>..<baseline>`, blocked scope, and **only** `Human decisions` (never the full plan or plan path). On `routine`, the single combined worker receives both briefs plus the plan's contract (or stated intent). Surface notable `Where next` notes or `Human decisions` challenges in a visible message as soon as Maintainer finishes.

**Repair & Verify loop** (keep repair commits separate on top of `<baseline>`; do **not** squash mid-flight):
- **Round 1 repair:** if Round 1 returns any accepted actionable findings (including Round 1 `medium` or leanness improvements that fit scope without contradicting `Human decisions`), dispatch one `implementer` with the plan (or intent) and all in-scope findings. Automated repair never overrides `Human decisions` without checking with the operator; route advisory `worth-second-guessing` items from Maintainer or Cold PR straight to the final report instead of auto-applying them. Hold findings to the plan/intent: reject unrequested scope unless it fixes a real defect; escalate to the operator if removing an approved safeguard/feature would change scope or operational contract.
- **Round 2+:** open only while any `critical` or `high` finding remains open. Resume each original reviewer handle whose findings were repaired (or Maintainer if repairs made nontrivial changes) with the repair delta (`jj diff --git --from <previous> --to <repair>`) plus fixes and rebuttals. Skip resuming reviewers with no blocking findings and no findings repaired, and skip re-review on a rebuttal-only round.
- **Caps & failures:** stop at the tier's round cap (Round 1 counts) or on oscillation and mark remaining findings `unresolved`. Never downgrade a severity to pass a round. A failed or malformed reviewer report is a failed round, not a pass—fix the cause and rerun up to twice per reviewer (not counted against the cap), then mark incomplete/`unresolved`.

Record `<latest>` after the loop settles.

## 2. Cleanup

Skip if the plan designates no temporary tests/artifacts, or if open `critical`/`high` findings prevent safe removal (note deferral in the report). Otherwise, dispatch one `implementer` to remove only the designated temporary items, verify retained checks, commit on top, and update `<latest>`.

## 3. Cold PR

Run per the Tier Matrix (`thorough` and `critical` always; skip on `routine`).

Dispatch one fresh reviewer from the tier's review group with `references/cold-pr.md`, `<base>..<latest>`, and any blocked scope (**no plan, no prior review context**). Deduplicate `defect`s against existing unresolved findings. If any `critical` or `high` `defect` remains:
1. Run **one** `implementer` repair pass covering all Cold PR `defect`s (held to the plan/intent as in Step 1).
2. Unconditionally resume the same Cold PR reviewer once on `<pre_cold>..<post_cold>`. Mark anything still open `unresolved` and update `<latest>`.

## 4. Finalize

Run `<skill_dir>/qg check -R <workspace> <base> @-`. Skip if `commits: 1` (and no plan-defined split is missing), if the stack already matches the plan's verified commit sequence with no trailing repair/cleanup commits, or if open `critical`/`high` findings break build/test checks.

Otherwise, record `<pre_finalize>` (`<latest>`) and dispatch one `implementer` with `references/finalize.md`, `<workspace>`, `<base>`, `<pre_finalize>`, any plan-defined commit sequence, the build/test check command, and `<skill_dir>/qg`. Require `qg verify-reorg -R <workspace>` to exit 0.

## 5. Prose

Always run when at least one commit exists in `<base>..@-` (runs **last** so final code comments, docs, and commit messages are polished once and never overwritten).

1. Load `prose` and dispatch a `docs` writer in `<workspace>` on `<base>..@-` (authorized to rewrite commits within this task's range): polish changed comments, docs, and commit messages (`jj describe` addressing commits by **change ID**, since describing rewrites commit IDs). Any file edits to comments/docs must be squashed into their owning commits (never a trailing `"Polish prose"` commit), and if code files were touched, re-run the check/test command.
2. On `thorough` and `critical`, run `<skill_dir>/qg dump-range -R <workspace> <base> @- --out <scratch_file>` and run the `prose_editor` review loop (max 2 rounds, resuming the original `docs` writer for fixes).
3. Run `<skill_dir>/qg check -R <workspace> <base> @-` to verify clean tree, zero conflicts, and linear history, and record the returned `tip` as canonical `<final>`.

## 6. Report

Return this 3-section report (omit `Things to know` or `Unresolved findings` only when completely empty):

1. **Overview:**
   - Outcome (`complete`, `complete with unresolved findings`, `partially complete (blocked)`, or `blocked`), `<base>..<final>` commit IDs, review level, short summary of what changed, and acceptance-criterion verification (commands and results, noting any unverified criterion or deferred cleanup).
   - Mandatory 1-line `Passes:` ledger listing every step's outcome or explicit skip reason, e.g.:
     `Passes: R1(2C+1M, 2r) → cleanup(skip: none) → cold-pr(1H fixed, verified) → finalize(3 commits, verify-reorg ok) → prose(writer+editor)`
2. **Things to know** (use only the non-empty labels, in this exact order):
   - **Worth second-guessing:** 0 to 3 concise decision cards naming what was chosen (with rejected alternatives from `Human decisions`), any simpler post-implementation option spotted by Maintainer or Cold PR (`worth-second-guessing`), reversal cost, exact `file:line` hunk, and a short exhibit (before/after caller or failure table) when helpful.
   - **Blocked:** bounded decision the operator must make and what remains unimplemented.
   - **Beyond plan:** anything added beyond the plan/intent and why it stayed.
   - **Rebutted:** rebutted findings with one-line evidence.
   - **Reader questions:** `reader-question` items from Maintainer / Cold PR.
   - **Second-look / follow-ups:** Maintainer `Where next`, unapplied improvements, and incidental out-of-scope observations (`file:line` and evidence, TODO-ready; do not search for or fix them).
3. **Unresolved findings:** a single fenced, pasteable handoff block containing plan path (if any), `<base>` and `<final>` commit IDs, review level, any blocked decision/remaining scope, and per finding: ID, severity, `file:line`, why unresolved, what to do, and evidence.

When drafting a PR description from this report, carry forward the rejected-alternative context from `Human decisions`.
