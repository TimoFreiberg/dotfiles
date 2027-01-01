---
name: review-tiers
description: "Review level rubric (standard, critical) shared by planning and orchestration."
---

Judge risk, not size. Use the `delegate` skill to resolve the entire
Correctness batch once and launch its reviewers in parallel; other roles get
one worker each.

- **Standard** is the default for normal feature, bugfix, and refactor work.
  Use `review_standard` with `--count 2` for the first two distinct families at
  `medium` reviewer effort. Cap at 4 rounds.
- **Critical** is for high-blast-radius infrastructure, security, data-loss, or
  rollout-sensitive changes (or on explicit request). Use `review_critical`
  with `--all` for every configured family, plus a Production-Readiness
  reviewer, all at `high` reviewer effort. Cap at 4 rounds.
