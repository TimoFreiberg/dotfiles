---
name: delegate
description: "Use when a workflow chooses a model group or requests cross-family CLI workers. Resolve each batch before dispatching it."
---

In Polytoken, use its built-in model groups and job tools. For a batch, set
`model_override` to `mg:<group>` with the full count in one call. On resume,
use the original job and concrete model.

In CLI and desktop sessions, identify the parent harness as `claude`,
`codex` or `agy`. Over SSH use the remote machine’s checkout, config,
credentials and CLI tools. Use `$HOME/.local/bin/delegate` if absent from PATH.
Run `delegate resolve GROUP --host HOST --count N` once for the whole batch
(default one, `--all` for every family). Add `--portable` for cross-desktop
resume. This only plans work. Check the roster before launching anyone.

For each route, record its role. Launch independent assignments in parallel.

- `native` — use your own subagent tool with the returned model and keep its
  handle. If that model is unavailable natively, resolve the same batch with
  `--portable` and use only the replacement for that alias.
- `run` — run
  `delegate run RUN_ID --cwd WORKSPACE --prompt-file FILE`. Keep the run ID.
  Use a private prompt file with the assignment, boundaries, absolute paths,
  and expected result. The child has no parent transcript. Workers have full
  permissions. Give reviewers explicit no-edit instructions.

Use the host’s background shell when available. With a blocking shell,
start independent commands in the same shell with separate output files,
then wait for each PID and check every exit code. Keep the shell alive.
If native delegation is unavailable, use `--portable` from the start.

Check `delegate list` for active/recent runs, `delegate status RUN_ID` for
progress (`--transcript`, with optional `--tail N`, for a minified transcript),
or `delegate cancel RUN_ID` to request interruption. Wait for the shell result. Require exit zero and
`completed`. Read `response` or the response file in `artifacts`. Surface
login instructions and failures in the parent session, including over SSH. Don't silently substitute another reviewer.

Follow up via the native handle or `delegate resume RUN_ID --prompt-file FILE`.
Never reselect a group for a follow-up. If context is missing, report that
before replacing the worker. Don't delegate the same assignment recursively.
