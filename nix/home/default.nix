{ config, lib, pkgs, ... }:
let
  cfg = config.dotfiles;
  custom = import ../packages.nix {
    inherit pkgs;
    releasesFile = cfg.releasesLockFile;
  };
in {
  imports = [ ./shell.nix ./dev.nix ./agents.nix ./gui.nix ];

  options.dotfiles = {
    repoDir = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/dotfiles";
      description = "Location of the dotfiles checkout.";
    };
    releasesLockFile = lib.mkOption {
      type = lib.types.path;
      default = ../releases.json;
      description = "Optional local release lock file overriding nix/releases.json.";
    };
    fleetDir = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional path to the local fleet repository (directory containing flake.nix and fleet.json).";
    };
    secretsDir = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/.local/state/secrets";
      description = "Directory holding per-secret 0600 files (created 0700 on activation).";
    };
    secretFiles = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      default = {};
      description = "Map of env var name to secret file path (relative paths resolve under dotfiles.secretsDir; absolute paths are used as-is).";
    };
    user.name = lib.mkOption { type = lib.types.str; description = "Jujutsu author name."; };
    user.email = lib.mkOption { type = lib.types.str; description = "Jujutsu author email."; };
  };

  config = {
    xdg.enable = true;
    xdg.configFile = lib.mkIf (cfg.fleetDir != null) {
      "nix/fleet-dir".text = "${cfg.fleetDir}\n";
    };
    programs.home-manager.enable = true;
    home.stateVersion = lib.mkDefault "25.05";
    # bin/update holds nixpkgs-unstable on a 24h cooldown while tracking Home Manager master,
    # so version strings can briefly diverge around NixOS release branch-offs.
    home.enableNixpkgsReleaseCheck = false;
    programs.jujutsu.package = custom.jj;
    home.packages = with pkgs; [
      _1password-cli bun cargo-binstall cargo-nextest cargo-sweep curl delta eza fd gh git jq just neovim
      nodejs ripgrep ripgrep-all rustup shellcheck tig tokei trash-cli uv zstd
      custom.jcw custom.lavish-hub custom.lavish-axi custom.polytoken
    ];
    home.sessionVariables = {
      EDITOR = "nvim";
      VISUAL = "nvim";
      LAVISH_AXI_HOST = "127.0.0.1";
      LAVISH_AXI_TELEMETRY = "off";
      BUN_INSTALL = "$HOME/.bun";
    };
    home.sessionPath = [
      "${config.dotfiles.repoDir}/bin"
      "${config.home.profileDirectory}/bin"
      "/nix/var/nix/profiles/default/bin"
      "${config.home.homeDirectory}/.local/bin"
      "${config.home.homeDirectory}/.cargo/bin"
      "${config.home.homeDirectory}/.bun/bin"
      "${config.home.homeDirectory}/bin"
    ] ++ lib.optionals pkgs.stdenv.hostPlatform.isDarwin [ "/opt/homebrew/bin" ];
  };
}
