# Guidelines for my dotfiles repo

Last verified: 2026-12-22

## Deployment layout

Home Manager wires configuration from `nix/home/` (primarily `agents.nix`,
`dev.nix`, and `gui.nix`) and source files in `config/`, `agents/`, and `bin/`.
Edit source files in this checkout rather than deployed targets in `$HOME`.

Non-obvious gotchas:

- `config/polytoken/AGENTS.md` is copied as a `0600` regular file to
  `~/.config/polytoken/AGENTS.md` on activation because Polytoken ignores
  symlinks there, and symlinked to `~/.gemini/config/AGENTS.md` (Antigravity),
  `~/.claude/CLAUDE.md` (Claude Code), `~/.codex/AGENTS.md` (Codex), and
  `~/.config/pi/agent/AGENTS.md` (`pi`). `agents/AGENTS.md` and
  `config/pi/agent/*` are in-repo symlinks; `agents/agents/` deploys to `pi`
  only; root `AGENTS.md` is repo-only.
- Out-of-store symlinks (`bin/{polytoken-wrap,wrap-details,herdr-polytoken}`,
  `config/karabiner/`, `config/zed/keymap.json`) take effect immediately and
  write GUI edits back.
- Everything else is copied into the Nix store from committed `main` (not
  uncommitted `@`), so edits take effect only after committing, pointing `main`
  at the commit with `jj bookmark set main -r @-`, refreshing the local
  `dotfiles` flake input, and switching Home Manager (or running `bin/update`
  after updating `main`). On fleet-managed machines (see `docs/fleet.md`),
  `bin/update` automatically delegates to `update-all --fast` (`update --full`
  for a full update). On standalone machines, the local flake template in
  `README.md` selects the optional release lock outside the checkout:

```sh
nix flake update dotfiles --flake "path:$HOME/.config/nix/local"
home-manager switch --flake "path:$HOME/.config/nix/local#default"
```

## Portability

- Must work on both macOS and Linux (desktop Linux not actively used, don't break it)
- Assume the repo lives at `~/dotfiles`, and never hardcode the home directory
  path: use `$HOME`. The username varies across machines (`timo`, `tfreiberg`)
- No private identifying info, API keys, secrets, or work-specific details in
  this repo. It's public.
- Generate hook configs through Home Manager using `config.dotfiles.repoDir`
  and `${pkgs.python3}/bin/python3` rather than referencing `$HOME` at runtime
  (a session exporting a temporary `HOME` breaks global hooks). Elsewhere in
  scripts and configs, use `$HOME` not `~` (tilde doesn't expand in most
  non-shell contexts like JSON config, Python, permission rule patterns).

## Version Control

Edit directly in the default workspace (`default@`) rather than `.workspaces/`,
overriding the global workspace rule.
After committing, the current change should be empty.
This repo uses git mostly for syncing and backup, so when done with the task,
update the main bookmark and push: `jj bookmark set main -r @- && jj git push`.
(If origin updated, `jj git fetch` and `jj rebase -d main@origin`, resolving any conflicts)
