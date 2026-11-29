# Linux and macOS installation

This repository exports a shared Home Manager module (`dotfiles.homeManagerModules.default`)
and custom CLI packages for macOS (`aarch64-darwin`) and Linux (`aarch64-linux`,
`x86_64-linux`). Machine-specific settings (system, username, home directory,
Jujutsu identity, and local flake locks) live in an untracked flake at
`~/.config/nix/local` outside this public repository.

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
    dotfiles.url = "path:/absolute/home/path/dotfiles";
    dotfiles.inputs.nixpkgs.follows = "nixpkgs";
    dotfiles.inputs.home-manager.follows = "home-manager";
  };

  outputs = { nixpkgs, home-manager, dotfiles, ... }:
    let
      system = "<system>";
      pkgs = nixpkgs.legacyPackages.${system};
    in {
      homeConfigurations.default = home-manager.lib.homeManagerConfiguration {
        inherit pkgs;
        modules = [
          dotfiles.homeManagerModules.default
          {
            home.username = "<username>";
            home.homeDirectory = "/absolute/home/path";
            home.stateVersion = "25.05";
            dotfiles.user.name = "<author name>";
            dotfiles.user.email = "<author email>";
          }
        ];
      };
    };
}
```

Before running the first switch, check for existing unmanaged files that Home
Manager will refuse to overwrite and back up anything you want to keep. On a
Mac where Karabiner-Elements has already created a real `~/.config/karabiner`
directory, move or back it up first (`nix/home/gui.nix` links
`~/.config/karabiner` directly to `config/karabiner` in the checkout and aborts
activation if a real directory is in the way).

Run the initial switch:

```sh
nix run nixpkgs#home-manager -- switch --flake "path:$HOME/.config/nix/local#default"
```

Keep `dotfiles.url` as a `path:` input rather than `git+file:`. A `git+file:`
input omits gitignored files, so Nix would miss `nix/releases.lock.json`
written by `nix/update-releases`. Because a `path:` input hashes the full
directory tree including `.jj/` (which can change even during read-only `jj`
commands that snapshot the working copy), Nix fails with a NAR hash mismatch
against `~/.config/nix/local/flake.lock` when `.jj/` has changed since the last
lock. Refresh the `dotfiles` input right before a manual switch, or run
`$HOME/dotfiles/bin/update` to pull, refresh pins, and switch in one step:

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
