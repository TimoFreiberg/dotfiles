# Finalize Implementer Brief

Rewrite commit history **in-place** on `<base>` so the deliverable has a clean, atomic, buildable commit sequence whose final tree is identical to `<pre_finalize>`. Do not create a separate `jj` workspace.

## Procedure
1. Inspect `<base>..<pre_finalize>` (`jj log` and `jj diff --stat`) and any plan-defined commit sequence supplied by the coordinator.
2. Squash repair and cleanup commits into their owning commits, or split/reorganize into an atomic, independently reviewable commit sequence (preserving any plan-defined sequence). Write clear working commit messages per `AGENTS.md` (Prose will polish final wording in the next step).
3. Ensure `@` is empty on top of your new tip `<new_tip>`, and **abandon any dangling pre-reorg side-stack**:
   ```sh
   jj -R <workspace> abandon '<base>..<pre_finalize> ~ ::<new_tip>'
   ```
4. Run the verification helper targeting `<workspace>` (passing `--cmd` with the build/test check command when one exists):
   ```sh
   <qg_path> verify-reorg -R <workspace> <base> <pre_finalize> @- [--cmd "<check_cmd>"]
   ```
   Require exit 0 (`tree_equivalent` and, when `--cmd` is supplied, `per_commit_check: ok`).
5. Report the new `<tip>` commit ID, final commit list, and `qg verify-reorg` output.
