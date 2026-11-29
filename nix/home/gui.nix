{ config, lib, pkgs, ... }:
let cfg = config.dotfiles;
in {
  # Karabiner-Elements needs ~/.config/karabiner to link directly to the checkout rather than through mkOutOfStoreSymlink's /nix/store hop.
  # Abort if ~/.config/karabiner is a real directory, because ln -sfn would nest a link inside it instead of replacing it.
  home.activation.checkKarabinerDirectory = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin (
    lib.hm.dag.entryBefore [ "writeBoundary" ] ''
      target="${config.xdg.configHome}/karabiner"
      if [ -d "$target" ] && [ ! -L "$target" ]; then
        echo "Refusing to replace real Karabiner directory: $target; move or back it up first" >&2
        exit 1
      fi
    ''
  );
  home.activation.linkKarabinerDirectory = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin (
    lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      run mkdir -p "${config.xdg.configHome}"
      run ln -sfn "${cfg.repoDir}/config/karabiner" "${config.xdg.configHome}/karabiner"
    ''
  );
  xdg.configFile."zed/keymap.json".source =
    config.lib.file.mkOutOfStoreSymlink "${cfg.repoDir}/config/zed/keymap.json";
}
