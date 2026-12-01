# Fleet Setup Pattern

This repository can be consumed in two ways:

1. **Standalone** — a single machine with an untracked flake at `~/.config/nix/local/flake.nix` (see `README.md`).
2. **Fleet** — a separate (typically private) flake repository that manages multiple machines (for example, a personal fleet or a work fleet) and imports `dotfiles.homeManagerModules.default`.

Keeping host inventories, private inputs, and machine-specific settings in a separate fleet repository lets this public `dotfiles` repo stay portable and free of private details while sharing the same Home Manager modules, packages, and release-pinning tooling.

## Directory layout

A fleet repository follows this layout (either at the repo root or in a subdirectory such as `<repo>/nix-hosts/`):

```text
<fleet-dir>/
├── flake.nix            # Imports dotfiles.homeManagerModules.default
├── flake.lock           # Shared lock across all hosts in the fleet
├── fleet.json           # Host inventory and update policy (control plane, hosts, cooldown, vetting)
├── releases.lock.json   # Pinned GitHub release versions (updated via dotfiles/nix/update-releases)
├── hosts/<host>/        # Per-host Home Manager / NixOS modules
├── modules/             # Fleet-wide modules (adds <fleet-dir>/bin to home.sessionPath)
└── bin/
    ├── fleet-update     # Fleet updater implementation
    └── update-all       # Symlink -> fleet-update (entry point on PATH)
```

## Wiring `dotfiles` in a fleet flake

In `<fleet-dir>/flake.nix`, import `dotfiles` and pass its module to each host's Home Manager configuration, pointing `dotfiles.releasesLockFile` at the fleet's `releases.lock.json`:

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    dotfiles = {
      url = "github:TimoFreiberg/dotfiles/main";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };
  };

  outputs = { nixpkgs, home-manager, dotfiles, ... }: {
    # Each host imports dotfiles.homeManagerModules.default plus a fleet module that sets:
    #   dotfiles.releasesLockFile = ./releases.lock.json;
    #   home.sessionPath = [ "${fleetDir}/bin" ];
  };
}
```

Refresh release pins into the fleet repo with the shared updater from `dotfiles`:

```sh
"$HOME/dotfiles/nix/update-releases" "<fleet-dir>/releases.lock.json"
```

## Updater contract (`update-all`)

Fleet repositories expose `<fleet-dir>/bin/update-all` (typically a symlink to `fleet-update`) on `PATH` via `home.sessionPath`, supporting at minimum:

- `update-all` — full manual update (24h `nixpkgs` cooldown, Home Manager + Homebrew on macOS, and deployment to reachable remote hosts).
- `update-all --fast` — fast-lane update: bumps `dotfiles`, `releases.lock.json`, and any fleet-local fast inputs, builds, commits/pushes lock updates, and switches Home Manager without waiting on a full `nixpkgs` / Homebrew pass.
- `update-all --nightly` *(optional)* — scheduled autonomous run that builds candidates, vets the closure diff, and either switches or holds for interactive review.

## Integration with `bin/update`

`~/dotfiles/bin/update` detects whether the current machine is fleet-managed before running the standalone `~/.config/nix/local` workflow.

Detection checks two things:
1. `update-all` is on `PATH`.
2. Resolving `update-all` (following symlinks) lands in `<fleet-dir>/bin/` where both `<fleet-dir>/flake.nix` and `<fleet-dir>/fleet.json` exist.

When a fleet setup is detected, `bin/update` delegates to `update-all`:

| Invocation | Runs | Why |
|------------|------|-----|
| `update` | `update-all --fast` | Full updates typically run on a nightly schedule; interactive runs usually want a quick `dotfiles` + release-pin switch. |
| `update --full [args...]` | `update-all [args...]` | Opt in to a full manual fleet update. |
| `update <args...>` | `update-all <args...>` | Forwards fleet-specific flags (`--wake`, `--nightly`, `--no-vet`, `--help`, etc.) directly. |

When no fleet setup is detected, `bin/update` falls back to the standalone `~/.config/nix/local/flake.nix` workflow and exits early with a clear error if that flake does not exist.
