{ config, lib, pkgs, ... }:
let
  custom = import ../packages.nix { inherit pkgs; };
in {
  imports = [ ./shell.nix ./dev.nix ./agents.nix ./gui.nix ];

  options.dotfiles = {
    repoDir = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/dotfiles";
      description = "Location of the dotfiles checkout.";
    };
    user.name = lib.mkOption { type = lib.types.str; description = "Jujutsu author name."; };
    user.email = lib.mkOption { type = lib.types.str; description = "Jujutsu author email."; };
  };

  config = {
    xdg.enable = true;
    programs.home-manager.enable = true;
    home.stateVersion = lib.mkDefault "25.05";
    # bin/update holds nixpkgs-unstable on a 24h cooldown while tracking Home Manager master,
    # so version strings can briefly diverge around NixOS release branch-offs.
    home.enableNixpkgsReleaseCheck = false;
    home.packages = with pkgs; [
      bun cargo-binstall cargo-nextest cargo-sweep delta eza fd gh jq just neovim
      nodejs ripgrep ripgrep-all rustup shellcheck tokei uv
      custom.jcw custom.lavish-hub custom.lavish-axi
    ];
    home.sessionVariables = {
      EDITOR = "nvim";
      VISUAL = "nvim";
      LAVISH_AXI_HOST = "127.0.0.1";
      LAVISH_AXI_TELEMETRY = "off";
      BUN_INSTALL = "$HOME/.bun";
      NOTE_FILE = "$HOME/Dropbox/notes/notes.md";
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
