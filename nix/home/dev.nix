{ config, lib, pkgs, ... }:
let
  cfg = config.dotfiles;
  nvimFiles = [ "init.vim" "plug.vim" "leader.lua" "git.lua" "appearance.vim" "autoload/plug.vim" ];
  scripts = [ "polytoken-wrap" "wrap-details" "herdr-polytoken" "disk-cleanup" "update-t3code-app" ];
in {
  programs.jujutsu = {
    enable = true;
    settings = {
      user = { name = cfg.user.name; email = cfg.user.email; };
      templates.draft_commit_description = ''
        concat(
          builtin_draft_commit_description,
          "\nJJ: ignore-rest\n",
          diff.git(),
        )
      '';
      revset-aliases = {
        "closest_merge(to)" = "heads(::to & merges())";
        branch_leaves = "((roots(trunk()..@)::) ~ ::@) ~ empty()";
        current_stack = "roots(immutable_heads()..@):: | parents(roots(immutable_heads()..@))";
      };
      template-aliases = {
        flat_log = ''
          if(current_working_copy, "@ ", "  ")
          ++ change_id.short(8)
          ++ " <- [" ++ parents.map(|p| p.change_id().short(8)).join(",") ++ "]"
          ++ if(bookmarks, " (" ++ bookmarks ++ ")")
          ++ if(empty, " (empty)")
          ++ if(conflict, " (conflict)")
          ++ " " ++ description.first_line() ++ "\n"
          ++ if(!immutable && parents.all(|p| p.immutable()), "\n")
        '';
      };
      aliases = {
        stack = [ "rebase" "--after" "trunk()" "--before" "closest_merge(@)" "--revisions" ];
        stage = [ "stack" "closest_merge(@)+:: ~ empty()" ];
        restack = [ "rebase" "--onto" "trunk()" "--source" "roots(trunk()..) & mutable()" "--simplify-parents" ];
        slip = [ "rebase" "--before" "closest_merge(@)" "--after" ];
        flat-log = [ "log" "--no-graph" "-r" "current_stack" "-T" "flat_log" ];
        flat-log-all = [ "log" "--no-graph" "-T" "flat_log" ];
      };
      ui = { default-command = "log"; conflict-marker-style = "git"; };
    };
  };
  programs.tmux = {
    enable = true; historyLimit = 10000; terminal = "tmux-256color";
    baseIndex = 1; mouse = true; keyMode = "vi"; escapeTime = 0; focusEvents = true; clock24 = true;
    extraConfig = ''
      set -g status-keys emacs
      set -g set-clipboard on
      set -g renumber-windows on
      bind-key h select-pane -L
      bind-key j select-pane -D
      bind-key k select-pane -U
      bind-key l select-pane -R
      bind -r H resize-pane -L 5
      bind -r J resize-pane -D 5
      bind -r K resize-pane -U 5
      bind -r L resize-pane -R 5
      bind | split-window -h -c "#{pane_current_path}"
      bind - split-window -v -c "#{pane_current_path}"
      bind c new-window -c "#{pane_current_path}"
      bind r source-file ~/.config/tmux/tmux.conf \; display "Config reloaded"
      bind-key -T copy-mode-vi y send-keys -X copy-selection
      set -g display-time 2000
      set -g extended-keys always
    '';
  };
  # Generate ~/.config/ghostty/config without installing Ghostty from nixpkgs.
  programs.ghostty = {
    enable = true; package = null; systemd.enable = false;
    settings = {
      font-family = "Comic Code"; font-size = 18; font-feature = [ "-calt" "-liga" "-dlig" ];
      theme = "Dracula"; command = lib.getExe config.programs.fish.package;
      shell-integration-features = "ssh-terminfo,ssh-env";
    } // lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin { macos-option-as-alt = true; };
  };
  xdg.configFile = {
    "tig/config".source = ../../config/tig/config;
  } // lib.genAttrs (map (name: "nvim/${name}") nvimFiles) (name: {
    source = ../../config + "/${name}";
  });
  # Link wrapper scripts directly to the checkout so edits in bin/ apply without switching.
  home.file = (lib.genAttrs (map (name: ".local/bin/${name}") scripts) (name: {
    source = config.lib.file.mkOutOfStoreSymlink "${cfg.repoDir}/bin/${baseNameOf name}";
  })) // {
    ".local/bin/polytoken-remote".source = pkgs.writeShellScript "polytoken-remote" ''
      export PATH="${pkgs.rsync}/bin:$PATH"
      exec ${pkgs.python3}/bin/python3 "${cfg.repoDir}/bin/polytoken-remote" "$@"
    '';
  };
  launchd.agents.polytoken-remote-sync = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    enable = true;
    config = {
      ProgramArguments = [ "${pkgs.python3}/bin/python3" "${cfg.repoDir}/bin/polytoken-remote" "sync-configured" ];
      StartInterval = 3600;
      RunAtLoad = true;
      EnvironmentVariables = {
        PATH = "${pkgs.rsync}/bin:/usr/bin:/bin:/usr/sbin:/sbin:${config.home.homeDirectory}/.nix-profile/bin:${config.home.homeDirectory}/.local/bin";
        XDG_CONFIG_HOME = config.xdg.configHome;
        XDG_DATA_HOME = config.xdg.dataHome;
      };
    };
  };
  systemd.user.services.polytoken-remote-sync = lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
    Unit.Description = "Sync configured remote Polytoken session archives";
    Service = {
      Type = "oneshot";
      ExecStart = lib.escapeShellArgs [ "${pkgs.python3}/bin/python3" "${cfg.repoDir}/bin/polytoken-remote" "sync-configured" ];
      Environment = [
        "PATH=${lib.makeBinPath [ pkgs.rsync pkgs.openssh ]}:${config.home.homeDirectory}/.nix-profile/bin:${config.home.homeDirectory}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        "XDG_CONFIG_HOME=${config.xdg.configHome}"
        "XDG_DATA_HOME=${config.xdg.dataHome}"
      ];
    };
  };
  systemd.user.timers.polytoken-remote-sync = lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
    Unit.Description = "Hourly remote Polytoken session sync";
    Timer = { OnBootSec = "1min"; OnCalendar = "hourly"; };
    Install.WantedBy = [ "timers.target" ];
  };
  launchd.agents.disk-cleanup = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    enable = true;
    config = {
      ProgramArguments = [ "${pkgs.python3}/bin/python3" "${cfg.repoDir}/bin/disk-cleanup" ];
      # Run weekly on Sunday at 04:00 (launchd runs missed calendar jobs after wake).
      StartCalendarInterval = [{ Weekday = 0; Hour = 4; Minute = 0; }];
      StandardOutPath = "${config.home.homeDirectory}/Library/Logs/disk-cleanup.log";
      StandardErrorPath = "${config.home.homeDirectory}/Library/Logs/disk-cleanup.log";
      EnvironmentVariables = {
        PATH = "/opt/homebrew/bin:/usr/local/bin:${config.home.homeDirectory}/.nix-profile/bin:${config.home.homeDirectory}/.local/share/mise/shims:${config.home.homeDirectory}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin";
        HOME = config.home.homeDirectory;
      };
    };
  };
  systemd.user.services.disk-cleanup = lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
    Unit.Description = "Weekly disk cleanup of caches, old versions, stale workspaces, and Cargo targets";
    Service = {
      Type = "oneshot";
      ExecStart = lib.escapeShellArgs [ "${pkgs.python3}/bin/python3" "${cfg.repoDir}/bin/disk-cleanup" ];
      Environment = [
        "PATH=${config.home.homeDirectory}/.nix-profile/bin:${config.home.homeDirectory}/.local/share/mise/shims:${config.home.homeDirectory}/.local/bin:/nix/var/nix/profiles/default/bin:/usr/local/bin:/usr/bin:/bin"
      ];
    };
  };
  systemd.user.timers.disk-cleanup = lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
    Unit.Description = "Weekly disk cleanup";
    Timer = { OnCalendar = "weekly"; Persistent = true; };
    Install.WantedBy = [ "timers.target" ];
  };
  # T3 ignores symlinked themes. Publish a regular file without changing the
  # selected theme on each machine (t3 theme set codex-desktop).
  home.activation.installT3Theme = let
    theme = lib.importJSON ../../config/t3/codex-desktop.json // {
      css = builtins.readFile ../../config/t3/codex-desktop.css;
    };
    file = pkgs.writeText "codex-desktop.json" (builtins.toJSON theme);
  in lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    t3Data="${config.home.homeDirectory}/.t3/userdata"
    t3Theme="$t3Data/themes/codex-desktop.json"
    run ${pkgs.coreutils}/bin/install -Dm600 ${file} "$t3Theme"
    # Before T3's first launch there is no ID. Leave all icons visible then.
    if [[ -f "$t3Data/environment-id" ]]; then
      t3Id=$(<"$t3Data/environment-id")
      if [[ "$t3Id" =~ ^[0-9a-fA-F-]{36}$ ]]; then
        run ${pkgs.gnused}/bin/sed -i "s/__LOCAL_ENVIRONMENT_ID__/$t3Id/g" "$t3Theme"
      fi
    fi
  '';
  launchd.agents.t3code = lib.mkIf (cfg.t3Server.enable && pkgs.stdenv.hostPlatform.isDarwin) {
    enable = true;
    config = {
      ProgramArguments = [ "${config.home.homeDirectory}/.local/share/mise/shims/t3" "serve" ] ++ cfg.t3Server.extraArgs;
      KeepAlive = true;
      RunAtLoad = true;
      WorkingDirectory = config.home.homeDirectory;
      StandardOutPath = "${config.home.homeDirectory}/Library/Logs/t3code.log";
      StandardErrorPath = "${config.home.homeDirectory}/Library/Logs/t3code.log";
      EnvironmentVariables = {
        HOME = config.home.homeDirectory;
        XDG_CONFIG_HOME = config.xdg.configHome;
        XDG_DATA_HOME = config.xdg.dataHome;
        DISABLE_AUTOUPDATER = "1";
        PATH = lib.concatStringsSep ":" [
          "${cfg.repoDir}/bin"
          "${config.home.profileDirectory}/bin"
          "/nix/var/nix/profiles/default/bin"
          "${config.home.homeDirectory}/.local/share/mise/shims"
          "${config.home.homeDirectory}/.local/bin"
          "${config.home.homeDirectory}/.cargo/bin"
          "${config.home.homeDirectory}/.bun/bin"
          "${config.home.homeDirectory}/bin"
          "/opt/homebrew/bin"
          "/usr/local/bin"
          "/usr/bin"
          "/bin"
          "/usr/sbin"
          "/sbin"
        ];
      };
    };
  };
  systemd.user.services.t3code = lib.mkIf (cfg.t3Server.enable && pkgs.stdenv.hostPlatform.isLinux) {
    Unit = {
      Description = "T3 Code background server";
      After = [ "network-online.target" ];
    };
    Service = {
      Type = "simple";
      ExecStart = lib.escapeShellArgs ([ "${config.home.homeDirectory}/.local/share/mise/shims/t3" "serve" ] ++ cfg.t3Server.extraArgs);
      WorkingDirectory = config.home.homeDirectory;
      Restart = "on-failure";
      RestartSec = 5;
      Environment = [
        "PATH=${lib.concatStringsSep ":" [
          "${cfg.repoDir}/bin"
          "${config.home.profileDirectory}/bin"
          "/nix/var/nix/profiles/default/bin"
          "${config.home.homeDirectory}/.local/share/mise/shims"
          "${config.home.homeDirectory}/.local/bin"
          "${config.home.homeDirectory}/.cargo/bin"
          "${config.home.homeDirectory}/.bun/bin"
          "${config.home.homeDirectory}/bin"
          "/usr/local/bin"
          "/usr/bin"
          "/bin"
        ]}"
        "XDG_CONFIG_HOME=${config.xdg.configHome}"
        "XDG_DATA_HOME=${config.xdg.dataHome}"
        "DISABLE_AUTOUPDATER=1"
      ];
    };
    Install.WantedBy = [ "default.target" ];
  };
}
