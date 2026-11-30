{ config, lib, pkgs, ... }:
let cfg = config.dotfiles;
in {
  xdg.configFile."karabiner" = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    source = config.lib.file.mkOutOfStoreSymlink "${cfg.repoDir}/config/karabiner";
  };
  xdg.configFile."zed/keymap.json".source =
    config.lib.file.mkOutOfStoreSymlink "${cfg.repoDir}/config/zed/keymap.json";
}
