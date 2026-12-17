# Cross-family delegation

The [delegate skill](skills/delegate/SKILL.md) coordinates the parent agent.
The [CLI](../bin/delegate) plans batches and runs external workers. It
doesn't open Rex tabs or start a daemon.

## Machine setup

Home Manager installs `delegate`, links each skill from both
`agents/skills` and `.agents/skills` into
`~/.agents/skills` and `~/.claude/skills`, and seeds
`$XDG_CONFIG_HOME/delegate/config.json` (default
`~/.config/delegate/config.json`) from [the example](delegate.example.json)
if absent. Edit that local file on each machine. Use exact model IDs available
to its logged-in CLIs. Changing the ID for `astra` updates future batches
across groups. Existing runs keep their original selection.

All three desktop hosts are assumed to have full permissions. External
workers run unattended with Codex's `--dangerously-bypass-approvals-and-sandbox`
or Claude Code and Antigravity's `--dangerously-skip-permissions`. Workers
can read credentials and modify files. A reviewer's no-edit instruction
isn't an enforced boundary. Use trusted workspaces.

The example assigns independent prose review to `prose_editor`, planning
a commit split to `commit_reorganizer`, and cross-family council discussions to
`council`. The `implementer` still applies the split. Pick the first model for
each role on each machine. If your local config predates these groups, add them
and any new target aliases there. Home Manager preserves existing configs. Group
names and target aliases must be disjoint; `delegate resolve` rejects configs
where a name appears in both.

## Desktop, CLI and SSH

Use the same host name in a desktop session and in its CLI. Both Codex and
Antigravity discover the shared skills in `~/.agents/skills`. Claude Code
reads `~/.claude/skills`. On SSH these paths, provider logins and model
selection belong to the remote account. Ensure the worker CLIs are on PATH.
A login failure prints instructions to stderr and JSON. SSH sessions skip
desktop alerts. Neither Rex nor a display is required.

Keep the controlling shell alive until the workers finish. For disconnect
survival, start the parent CLI inside a persistent terminal on the remote
machine. In a new parent session, use the saved external run IDs on that
machine. Use `--portable` for CLI modes without native subagent tools.

## Example from Claude Code

```sh
delegate resolve review_thorough --host claude --count 2
```

With the example configuration, this returns a roster like

```json
{
  "group": "review_thorough",
  "routes": [
    {"alias":"astra","cli":"codex","model":"gpt-6.3-astra","action":"run","run_id":"<id>"},
    {"alias":"opus","cli":"claude","model":"opus","action":"native"}
  ]
}
```

Nothing has started. Claude launches Opus through its native tool and
records the handle. In parallel it runs the following as a background shell
command, substituting the returned ID. Each external command stays attached
until the turn finishes. Use absolute paths in prompts.

```sh
delegate run "$id" --cwd "$workspace" --prompt-file "$brief"
```

The parent or operator can list runs with `delegate list [--running] [--json]`,
check `delegate status "$id"` (adding `--transcript`, and optionally `--tail N`,
for a minified plain-text transcript of tool calls and assistant messages), or
request cancellation with `delegate cancel "$id"`. While a turn is running, the
supervisor prints a compact heartbeat line to stderr every 30 seconds
(`DELEGATE_HEARTBEAT_SECONDS`, `0` to disable) and a final completion line on
exit. Wait for confirmed interruption. On a
successful turn, stdout contains a JSON object with the response, run ID,
provider session ID and artifact directory. Follow up with
`delegate resume "$id" --prompt-file "$followup"` from any host on this
machine. The external CLI must still have the original session. Native
handles stay with their parent. Add `--portable` to resolve when every
reviewer must be reachable from another desktop.

Groups are ordered. One CLI represents one family. `resolve` accepts either a
group name or a single target alias (e.g. `astra` or `opus`). Default to one
worker, use `--count N` for the first N distinct families, or `--all` for the
entire group. Resolve rejects insufficient diversity. Hosting changes
execution only. For example, from Codex the same roster uses a native
Astra and external Opus. From Antigravity both are external.

## Failures and privacy

Run and resume accept stdin instead of a prompt file. They return nonzero
on failure. Startup must produce a stream record within 90 seconds. The
default total timeout is 1800 seconds, adjustable with `--timeout SECONDS`.
A login failure recognized from CLI diagnostics returns `login_required`
and requests one OS notification per CLI until a successful run. Inspect
stderr for unrecognized failures. The host may have its own notifications.

Run state lives in `$XDG_STATE_HOME/delegate` (default
`~/.local/state/delegate`). Each numbered turn retains raw JSONL events,
stderr and any successful response. Treat those files as sensitive. They
are kept until removed. If a supervisor disappears, check the worker before
replacing it. A lost supervisor can't confirm that the child stopped.

Run the isolated tests with
`python3 -m unittest discover -s tests -p test_delegate.py`.
