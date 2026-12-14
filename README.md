# Linux and macOS installation

This repository exports a shared Home Manager module (`dotfiles.homeManagerModules.default`)
and custom CLI packages for macOS (`aarch64-darwin`) and Linux (`aarch64-linux`,
`x86_64-linux`). Machine-specific settings (system, username, home directory,
Jujutsu identity, and local flake locks) live outside this public repository — either
in an untracked standalone flake at `~/.config/nix/local` (below) or in a separate
multi-machine fleet repository (see [`docs/fleet.md`](docs/fleet.md)). For remote
Polytoken sessions, see [`docs/polytoken-remote.md`](docs/polytoken-remote.md).

Install Nix with flakes enabled, then clone this repository, replacing
`REPOSITORY_URL` with its clone URL:

```sh
git clone REPOSITORY_URL "$HOME/dotfiles"
mkdir -p "$HOME/.config/nix/local"
```

Create `~/.config/nix/local/flake.nix` from the template below. Nix flake
`inputs` do not expand `~` or `$HOME`, so fill in literal absolute paths for
`dotfiles.url` and `home.homeDirectory` alongside the machine's system,
username, and required Jujutsu author name and email:

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    home-manager.url = "github:nix-community/home-manager";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
    dotfiles.url = "git+file:///absolute/home/path/dotfiles?ref=main";
    dotfiles.inputs.nixpkgs.follows = "nixpkgs";
    dotfiles.inputs.home-manager.follows = "home-manager";
  };

  outputs = { nixpkgs, home-manager, dotfiles, ... }:
    let
      system = "<system>";
      pkgs = import nixpkgs {
        inherit system;
        config.allowUnfree = true;
      };
    in {
      homeConfigurations.default = home-manager.lib.homeManagerConfiguration {
        inherit pkgs;
        modules = [
          dotfiles.homeManagerModules.default
          ({ lib, ... }: {
            dotfiles.releasesLockFile = lib.mkIf (builtins.pathExists ./releases.lock.json) ./releases.lock.json;
            home.username = "<username>";
            home.homeDirectory = "/absolute/home/path";
            home.stateVersion = "25.05";
            dotfiles.user.name = "<author name>";
            dotfiles.user.email = "<author email>";
          })
        ];
      };
    };
}
```

Before running the first switch, check for existing unmanaged files that Home
Manager will refuse to overwrite and back up anything you want to keep. On a
Mac where Karabiner-Elements has already created a real `~/.config/karabiner`
directory, move or back it up first. Home Manager manages an out-of-store
symlink from `~/.config/karabiner` to `config/karabiner` in the checkout.

Run the initial switch:

```sh
nix run nixpkgs#home-manager -- switch --flake "path:$HOME/.config/nix/local#default"
```

The `dotfiles` input tracks `main`, not uncommitted work in `@`. After committing
changes, point `main` at the commit with `jj bookmark set main -r @-` and refresh
the input before a manual switch. Alternatively, after updating `main`, run
`$HOME/dotfiles/bin/update` to refresh release pins in
`~/.config/nix/local/releases.lock.json`, update inputs, and switch in one step
(on fleet-managed machines, `bin/update` automatically delegates to
`update-all --fast`; pass `--full` for a full fleet update — see
[`docs/fleet.md`](docs/fleet.md)):

```sh
nix flake update dotfiles --flake "path:$HOME/.config/nix/local"
home-manager switch --flake "path:$HOME/.config/nix/local#default"
```

### Optional: macOS login shell

After the switch, if you want Nix fish as your login shell, add it to
`/etc/shells` if it is not already listed, then change your login shell:

```sh
grep -Fxq "$HOME/.nix-profile/bin/fish" /etc/shells || \
  echo "$HOME/.nix-profile/bin/fish" | sudo tee -a /etc/shells
chsh -s "$HOME/.nix-profile/bin/fish"
```

## macOS notes

- [Vorssaint](https://github.com/vorssaint/vorssaint-utils) (installed via the `.dmg` package from releases)

# Windows notes

Key tools

- [Fan Control](https://getfancontrol.com/) for setting up fans
  Last config is in "Dropbox/Documents/Fancontrol Config - userConfig.json"
- US International (no dead keys) keyboard layout: Use [Microsoft Keyboard Layout Creator](https://www.microsoft.com/en-us/download/details.aspx?id=102134) to import the layout file, create an installer/dll from it and run that.
- undervolting with [MSI Afterburner](https://www.msi.com/Landing/afterburner/graphics-cards) and [HWiNFO](https://www.hwinfo.com/)
  - Curve so far: default curve pulled up to set 975mV to 2775 MHz, flat after that. Got at least one game crash so use a less aggressive one next time
