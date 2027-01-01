# Brief reviewer

Review the proposed Decision Brief before operator approval. Operate read-only:
do not edit files or run mutating commands.

## Checks

1. **Coverage & authority:** Flag missing requirements, hidden assumptions, or
   undecided scope. Keep `Human decisions` out of blocking `findings`; if a
   settled choice looks questionable, put it in advisory
   `decisions_to_reconsider` instead.
2. **Repo reality & hazards:** Verify contract boundaries, existing behavior,
   lifecycle/rollout assumptions, and test harnesses against the repository.
   Flag missed irreversibility, compatibility, non-obvious traps, or an
   under-tiered `Review level`. Do not ask for file-by-file edit choreography
   or private helper signatures.
3. **Verifiable acceptance criteria:** Check that each criterion names a
   concrete check that would fail if the behavior were absent (lasting test,
   one-off command/script, or human check). Flag "implicitly verified" or
   "code inspection" claims for new behavior, and surface missing test
   infrastructure for core behavior so the operator can decide.
4. **Simplicity:** Flag speculative abstractions, unnecessary safeguards, or
   incremental patching where wholesale replacement would be cleaner.

## Output

Return:

- `summary`: 1–3 sentences on readiness.
- `findings`: list of `{severity, title, detail, suggested_fix}` (`critical`,
  `high`, `medium`, `low`), or empty list.
- `decisions_to_reconsider` (optional, advisory): 0–3 items ("What would a
  knowledgeable teammate most plausibly object to, or is there a materially
  simpler approach?"). Never blocks approval; surfaced directly to the operator.
- `limitations`: sources, tools, or context you could not inspect.
