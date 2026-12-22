---
name: jj-workspaces
description: "Use when you want to work in an isolated jj working copy: parallel task, experimental scratch, subagent with its own tree. jj's equivalent of git worktrees: creating a workspace, working inside it from anywhere, and cleaning up without losing history."
---

A workspace is a separate checkout with its own `@` on the same repository.
History is shared: commits, rebases, and descriptions are visible from every
workspace at once, so never transfer commits between them. Hand off the
change ID instead. Use a workspace so your edits don't disturb `default@` or
other sessions sharing the checkout.

Verify that `.workspaces/` is gitignored, then create the workspace under
`<repo>/.workspaces/`, named after the task:

    jj workspace add --name NAME -r <base> <repo>/.workspaces/NAME

Never run a preparatory `jj new` in `default@`, and never nest a workspace
inside an existing `.workspaces/` checkout. Do not rely on `pushd`/`popd`
persisting across shell commands (some harnesses start a fresh shell per
command). Target the workspace with `--cwd`, absolute paths, per-command
`cd <repo>/.workspaces/NAME`, or `jj -R <repo>/.workspaces/NAME`.
If the workspace goes stale, follow the `jj` skill.

When the task is done, commit your work and leave the workspace in place for
operator review unless asked to remove it (stale workspaces are autoreaped by
`disk-cleanup`, which discards ignored/untracked files). To remove a workspace
manually, check that `@` is empty and `@-` holds the work, save any ignored or
untracked files worth keeping, run `jj workspace forget NAME` from the main
workspace, then `rm -rf <repo>/.workspaces/NAME`. The commit survives
forgetting. Integrating it elsewhere is a separate task.
