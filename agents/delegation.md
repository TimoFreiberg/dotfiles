# Cross-family delegation proposal

Keep the review strategy in skills. A small local command called `delegate`
selects models and runs external workers. The parent agent alone can invoke
its desktop's native subagent tools.

## One file per machine

Use `$XDG_CONFIG_HOME/delegate/config.json` (default
`~/.config/delegate/config.json`). Keep credentials in each CLI.
Replace the example model IDs with ones enabled on this machine.

```json
{
  "targets": {
    "writer": { "cli": "claude", "model": "sonnet" },
    "builder": { "cli": "agy", "model": "gemini-4-neon-high" },
    "critic": { "cli": "codex", "model": "<work GPT model ID>" }
  },
  "groups": {
    "docs": ["writer"],
    "implementer": ["builder"],
    "review_routine": ["critic"],
    "review_thorough": ["critic", "writer", "builder"],
    "review_maintainer": ["writer"],
    "review_critical": ["critic", "writer", "builder"]
  }
}
```

## Select once per batch

1. The host skill calls `delegate resolve review_thorough --count 2 --host claude`.
   Return JSON with an ordered entry per worker. Select the first two distinct
   families (GPT and Claude here) before considering the host. A third entry
   is eligible for a larger batch. Never silently substitute it. Reject missing
   targets or insufficient diversity before launching anything. Use `--all`
   for critical review. A CLI identifies one family in this first version.
2. Use a matching native worker if the host can honor the selected model,
   requested effort and unattended execution. Otherwise run the pinned route
   externally. Use `--portable` to force external execution for reviews that
   must resume across desktop sessions. A native ID belongs to its parent.
3. Run each external leg as a foreground child of the host's background shell
   tool. For example, `delegate run <route-id> --cwd DIR --prompt-file PATH`.
   Persist the resolved target in the run directory before returning a route ID.
   Do not resolve the group again on run or resume. Use the existing jj workspace
   rules for edits. Never let a delegated writer launch another writer.
4. Save the native handle or external run ID alongside each role. On repair,
   send the original reviewer the new range and findings to recheck. For CLI
   runs use `delegate resume <run-id> --prompt-file PATH`. If context is lost,
   report that explicitly before starting any replacement.

## External workers

Build argument arrays directly. Start without tool approvals as requested.
These flags give workers broad access to the user's files and credentials.
A review prompt does not enforce read-only access. Use an isolated environment
when that boundary matters. Never change global approval settings.

| CLI | Initial arguments | Resume |
| --- | --- | --- |
| Claude | `-p --output-format stream-json --verbose --dangerously-skip-permissions` | `--resume ID` |
| Codex | `exec --json --dangerously-bypass-approvals-and-sandbox` | `exec resume` with the same options and explicit ID |
| Antigravity | `--print --output-format stream-json --dangerously-skip-permissions` | `--resume ID` |

Supply the selected model and prompt per CLI. Close stdin after supplying the
prompt. Pin the working directory. Never use “latest” to resume. Test each CLI's
actual event format and resume behavior against installed versions.

Use a private per-run directory under `$XDG_STATE_HOME/delegate` (default
`~/.local/state/delegate`). Keep the target, working directory, session ID,
events, stderr and final result. Save session IDs as soon as available. Require
both process success and a valid final response. Emit compact progress on stderr
and return a JSON result with the run ID and artifact paths. The parent can
read `delegate status <run-id>` while doing other work. On interruption forward
the signal to the worker process group and verify exit. Keep interrupted runs
distinct from completed ones. No daemon needed.

## Notifications and Rex

Stay quiet on routine completion. On confirmed missing or expired authentication,
return `login_required` to the parent and issue one local notification per affected
CLI until login succeeds, even when Rex is muted. Name the CLI and next action,
never include prompt text, tokens or raw error output. Notify via the host if it
supports this reliably, otherwise use the OS. Deduplicate concurrent failures.
An explicit trust block, permission denial, quota error, and startup timeout are
separate failures. Don't infer a login failure from silence. Bound startup and
surface unexpected prompts instead of leaving a hung worker.

Use Rex only when someone wants a persistent terminal. Prefer a single muted
tab displaying a run's status and logs. To run workers inside Rex, create
a dedicated session and use `rex run -s SESSION --focus=false --json --wait`.
Have the child wait on a per-run ready file with a timeout. Read the new
window ID, then for each connected Rex app client run

```sh
rex -C "$client" do client.tab.mute window_id="$window" muted=true
```

Release the worker only after muting succeeds. Never omit the window ID.
If muting fails, cancel the waiting child and use a direct subprocess. Keep
machine-readable results on disk. A Rex terminal's screen is for inspection.
Stopping a local waiter alone doesn't prove the remote process stopped.

## First work-machine test

From Claude, resolve two portable reviewers. Interrupt one after its session ID
arrives, then resume it from Codex. Check the original model and context, distinct
families, no orphaned process, no permission prompts and no completion banners.
Simulate two concurrent login failures with a fake CLI and expect one alert.
Repeat without portable mode and check that only a matching, capable native
worker stays in the desktop. Test receipt of mute settings on newly connected
Rex clients before relying on them.
