# Polytoken local data directory

- `sessions-v1/<session-id>/` holds sessions run locally on this machine.
- `remote-sessions-v1/<host>/<session-id>/` holds superset mirrors of sessions
  run on remote hosts via `polytoken-remote`. Each session directory uses the
  same on-disk layout as `sessions-v1/` (`session.json`, `log.jsonl`, `shell/`,
  `tool-results/`, `scratch/`), minus `credential.json`.

When analyzing session history or transcripts across machines, inspect both
`sessions-v1/` and `remote-sessions-v1/*/`.
