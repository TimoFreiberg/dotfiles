---
name: delegate
description: "Use when asked to delegate to a specific model (e.g. Astra or Opus), seek a council review or discussion, or launch workers from a named group specified by a workflow."
---

In Polytoken, use its built-in model groups and job tools instead of the
`delegate` CLI. For a batch, set `model_override` to `mg:<group>` with the
full count in one call (for `--all`, use the count of distinct model families,
excluding provider fallbacks). On resume, use the original job and concrete
model.

In CLI and desktop sessions, identify the parent harness as `claude`,
`codex` or `agy`. Over SSH use the remote machine’s checkout, config,
credentials and CLI tools. Use `$HOME/.local/bin/delegate` if absent from PATH.
Resolve each batch before dispatching it: run
`delegate resolve NAME --host HOST --count N` once for the whole batch (`NAME`
is a group name or a target alias; default count one, `--all` for every family).
Add `--portable` for cross-desktop resume. This only plans work. Check the
roster before launching anyone.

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

For a **council** review or discussion, resolve `council --host HOST --all` (or
in Polytoken, launch `mg:council` via the job tool) so every configured family
runs in a fresh session (including your own family via a native subagent). Give
every peer the same independent brief, distilling any relevant session context
without leaking your preferred answer unless evaluating it is the task. Run
Round 1 blind in parallel. If there is material disagreement or an open-ended
discussion, run at most one cross-examination round by resuming each peer,
quoting the competing positions. You facilitate and synthesize: report consensus
and preserve unresolved dissent rather than voting or averaging disagreements
away.
