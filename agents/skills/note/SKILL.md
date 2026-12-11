---
name: note
description: "Use when the operator says `note: …`, wants to park a session next step into the global inbox, or when recording deferred per-repo technical follow-ups (e.g. from orchestrator)."
---

`note` manages two capture targets, configured under
`${XDG_CONFIG_HOME:-$HOME/.config}/note/`:

- **Global inbox:** `inbox` holds one absolute path (allowing a leading
  `$HOME/` or `~/`; expand only that prefix, never evaluate as shell code).
  If missing or invalid, or the inbox file is missing, ask for an existing
  inbox's path and save it with file tools.
- **Per-repo technical TODO directory:** `repo-todo-dir` holds one absolute
  directory path (same `$HOME/` or `~/` prefix rule). If `repo-todo-dir` is
  absent, fall back to a sibling `radar/` directory next to the global inbox
  file when it exists.

Where `<repo>` is the current repository's directory name and `<id>` is the
originating Polytoken session ID from verified context (`Session:` in the
main session's prompt, or the parent ID passed explicitly when delegated,
never a subagent's own ID or a guess; omit ` ·session:<id>` if unavailable):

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

Use when explicitly asked to park deferred refactoring/cleanup ideas for a
repo, or when invoked by @skill:orchestrator for out-of-scope follow-ups.

If no per-repo directory is configured or present, skip cleanly and report
that it is unconfigured.

Target file: `<repo-todo-dir>/Cleanup — <repo>.md`.

- If the file does not exist, create it with:

      ---
      status: Parked
      next: "Batch related cleanup follow-ups into a cleanup PR"
      ---

- Append only items that have a concrete next action and a real reason to
  revisit (drop speculative polish). Format each item as one concise bullet:

      - <what and where (`file:line` or symbol)> — <why it's worth revisiting>  ·<MM-DD> ·session:<id>

- Deduplicate against existing bullets, preserve all existing entries, and
  keep at most 15 bullets (trim the oldest only when exceeding 15).

Follow the version control instructions of the repo containing the target file.
