---
name: note
description: "Use when the operator says `note: …`, wants to park a session next step into the global inbox, or when recording deferred per-repo technical follow-ups (e.g. from orchestrator)."
---

`note` manages two capture targets, configured under
`${XDG_CONFIG_HOME:-$HOME/.config}/note/`:

- **Global inbox:** `inbox` holds one absolute path (allowing a leading
  `$HOME/` or `~/`; expand only that prefix, never evaluate as shell code).
  If missing or invalid, ask for an existing inbox's path when interactive;
  inside an autonomous run (e.g. @skill:orchestrator), skip cleanly, say why,
  and continue without blocking.
- **Per-repo technical TODO directory:** `repo-todo-dir` holds one absolute
  directory path (same `$HOME/` or `~/` prefix rule). If absent, fall back to
  a sibling `radar/` directory next to the global inbox when it exists; if
  neither exists, skip cleanly and report it.

Identify `<repo>` from the primary repository name (not a named `jj` workspace
directory like `w1`). `<id>` is the originating Polytoken session ID from
verified context (`Session:` in the main session's prompt, or the parent ID
passed explicitly when delegated, never a subagent's own ID or a guess; omit
` ·session:<id>` if unavailable).

## Global inbox

Append one line (no sub-bullets) to the end of `# Inbox`, creating the section
if missing:

- **Operator's words** (`note: …` or explicit text to jot down):

      - [ ] <the operator's words>  ·<repo> ·<MM-DD>

  Keep the wording, adding context only if it would be unreadable a week later
  without the file, PR, or error. Don't rewrite or polish it.

- **Next step from the session** (default when invoked without comment, or
  when asked to note what to do next on a task):

      - [ ] <next action>  ·<repo> ·<MM-DD> ·session:<id>

  Extract one succinct next action with enough task context to read later, not
  a handoff. Keep uncertainty or a paused idea open instead of turning it into
  a commitment. Draft `<next action>` directly using @skill:prose in direct
  mode (no subagent), keeping the operator scanning their inbox later in mind.
  The session ID is enough to recover full context through logs, so keep the
  line short—just enough to recognize the task.

## Per-repo technical TODO (cleanup card)

Use when asked to park deferred refactoring/cleanup ideas for a repo, or when
invoked by @skill:orchestrator for out-of-scope follow-ups.

Check `<repo-todo-dir>` for an existing cleanup card matching `<repo>` (e.g.
`Cleanup*<repo>.md`) and append to it. If none exists, create
`<repo-todo-dir>/Cleanup - <repo>.md` with:

    ---
    status: Parked
    next: "Batch related cleanup follow-ups into a cleanup PR"
    ---

Append only items with a concrete next action and a real reason to revisit:

    - <what and where (`file:line` or symbol)> — <why it's worth revisiting>  ·<MM-DD> ·session:<id>

Deduplicate against existing bullets and **never evict or delete** existing
entries. If the card exceeds ~15 bullets, leave everything intact and note
that it's ready for cleanup or grooming.

## Version control

Check the target repository's `AGENTS.md` for its version-control and
cross-repo rules. Publish **only** the capture you wrote without committing or
discarding unrelated work:

- On the normal path, commit just that file with
  `jj -R <target-repo> commit <file> -m "note: <short>"` (if the target file
  already has unrelated uncommitted edits or the checkout sits on unrelated
  history, append from a temporary `jj` workspace on `main` instead).
- Advance `main` and push only if the target repo's `AGENTS.md` authorizes it.
- If push fails, leave the local commit intact and report "committed locally,
  not pushed"—do not re-append.
