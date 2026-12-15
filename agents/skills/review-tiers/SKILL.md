---
name: review-tiers
description: "Review level rubric (routine, thorough, critical) shared by planning and orchestration."
---

Judge risk, not size. Use the `delegate` skill to resolve the entire
Correctness batch once. Launch its reviewers in parallel. Other roles get
one worker each.

- **Routine** covers local changes whose correctness is easy to see, such as
  docs, config or a contained fix with a direct test. Use `review_routine`
  with `--count 1` for one combined reviewer. Cap at 2 rounds.
- **Thorough** is the default for everything else, including public interfaces,
  persisted formats, concurrency and error handling. Use `review_thorough`
  with `--count 2` for the first two distinct families. Cap at 4 rounds.
- **Critical** requires an explicit request. Use `review_critical` with
  `--all` for every configured family. Cap at 4 rounds.
