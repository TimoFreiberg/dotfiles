# Fleet Setup Pattern

This repository can be consumed in two ways:

1. **Standalone** — a single machine with an untracked flake at `~/.config/nix/local/flake.nix` (see `README.md`).
2. **Fleet** — a separate (typically private) flake repository that manages multiple machines (for example, a personal fleet or a work fleet) and imports `dotfiles.homeManagerModules.default`.

Keeping host inventories, private inputs, and machine-specific settings in a separate fleet repository lets this public `dotfiles` repo stay portable and free of private details while sharing the same Home Manager modules, packages, release-pinning tooling, and fleet updater scripts (`nix/fleet/`).

## Directory layout

A fleet repository only needs its configuration and lock files (either at the repo root or in a subdirectory such as `<repo>/nix-hosts/`):

```text
<fleet-dir>/
├── flake.nix            # Imports dotfiles.homeManagerModules.default
├── flake.lock           # Shared lock across all hosts in the fleet
├── fleet.json           # Host inventory, input lists, and update/vetting policy
├── releases.lock.json   # Pinned GitHub release versions (updated via dotfiles/nix/update-releases)
├── hosts/<host>/        # Per-host Home Manager / NixOS modules
└── modules/             # Fleet-wide modules (sets dotfiles.fleetDir and dotfiles.releasesLockFile)
```

The shared fleet plumbing lives in `dotfiles`:

```text
dotfiles/
├── bin/
│   ├── fleet-update     # Symlink -> ../nix/fleet/fleet-update
│   └── update-all       # Symlink -> ../nix/fleet/fleet-update
└── nix/fleet/
    ├── fleet-update     # Fleet updater driven by <fleet-dir>/fleet.json
    ├── fleet-vet        # LLM closure vetter (polytoken exec)
    ├── fleet-rex-alert  # Rex OSC 7501 alert spawner
    ├── fleet-rex-review # Interactive review prompt in Rex
    ├── vet-schema.json
    └── facets/fleet-vet.md
```

## Wiring `dotfiles` in a fleet flake

In `<fleet-dir>/flake.nix`, import `dotfiles` and pass its module to each host's Home Manager configuration, pointing `dotfiles.releasesLockFile` and `dotfiles.fleetDir` at the fleet repo:

```nix
{
  # In a shared fleet Home Manager module:
  dotfiles.releasesLockFile = ../../releases.lock.json;
  dotfiles.fleetDir = "${config.home.homeDirectory}/nix-hosts";
}
```

Setting `dotfiles.fleetDir` writes `~/.config/nix/fleet-dir`, which tells `update`, `update-all`, and `fleet-update` which fleet repository this machine belongs to (can also be overridden via `$FLEET_DIR` or `--repo <dir>`).

## `fleet.json` schema

```json
{
  "controlPlane": "work-mac",
  "repoUrl": "git@github.com:org/repo.git",
  "remoteRepoDir": "~/mydesk",
  "subdir": "nix-hosts",
  "policy": {
    "nixpkgsCooldownHours": 24,
    "fastLaneInputs": ["dotfiles"],
    "fullInputs": ["dotfiles", "home-manager"],
    "fastLaneReleases": true,
    "evalRemoteHosts": true
  },
  "polytokenSymlinks": ["config.yaml", "permissions.local.yaml"],
  "vetting": {
    "enabled": true,
    "provider": "polytoken",
    "polytokenModel": "hydrogen(medium)",
    "rexSession": "fleet-update",
    "envFiles": { "EXAMPLE_KEY": "~/.local/state/example/api-key" },
    "envDefaults": { "OPTIONAL_KEY": "unused" }
  },
  "hosts": {
    "work-mac": { "kind": "darwin-hm", "local": true, "hmConfig": "work-mac" },
    "devbox": { "kind": "linux-hm", "sshHost": "devbox", "hmConfig": "devbox" }
  }
}
```

## Updater commands (`update-all` / `fleet-update`)

- `update-all` — full manual update (24h `nixpkgs` cooldown, Home Manager + Homebrew on macOS, and deployment to reachable remote hosts).
- `update-all --fast` — fast-lane update: bumps `policy.fastLaneInputs` + `releases.lock.json`, builds, commits/pushes lock updates, and switches Home Manager.
- `update-all --nightly` — scheduled autonomous run that builds candidates, vets the closure diff, and either switches or holds for interactive review in Rex.
- `update-all -v` / `--verbose` — stream full command output instead of compact per-change summaries.

## Integration with `bin/update`

`~/dotfiles/bin/update` checks `$FLEET_DIR`, `~/.config/nix/fleet-dir` (from `dotfiles.fleetDir`), and (for backwards compatibility) `update-all` on `PATH`. When a fleet setup is detected, it delegates to `fleet-update`:

| Invocation | Runs | Why |
|------------|------|-----|
| `update` | `update-all --fast` | Full updates typically run on a nightly schedule; interactive runs usually want a quick fast-lane switch. |
| `update --full [args...]` | `update-all [args...]` | Opt in to a full manual fleet update. |
| `update <args...>` | `update-all <args...>` | Forwards fleet-specific flags (`--wake`, `--nightly`, `--no-vet`, `-v`, `--help`, etc.) directly. |
