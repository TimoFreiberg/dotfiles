{ config, lib, pkgs, ... }:
let
  cfg = config.dotfiles;
  hasSecrets = cfg.secretFiles != {};
  resolveSecretPath = rawPath:
    if lib.hasPrefix "/" rawPath then rawPath else "${cfg.secretsDir}/${rawPath}";
  fishQuote = s: "'${lib.replaceStrings [ "\\" "'" ] [ "\\\\" "\\'" ] s}'";
  fishSecretsInit = lib.concatStringsSep "\n" (
    lib.mapAttrsToList (var: rawPath:
      let p = fishQuote (resolveSecretPath rawPath); in ''
        if test -r ${p}
          set -gx ${var} (string trim < ${p})
        end''
    ) cfg.secretFiles
  );
  posixSecretsInit = ''
    __load_secret_file() {
      if [ -r "$2" ]; then
        export "$1=$(tr -d '\r\n' < "$2")"
      fi
    }
  '' + lib.concatStringsSep "\n" (
    lib.mapAttrsToList (var: rawPath:
      "__load_secret_file ${var} ${lib.escapeShellArg (resolveSecretPath rawPath)}"
    ) cfg.secretFiles
  ) + "\nunset -f __load_secret_file\n";
  sessionPathDirs = map (lib.replaceStrings [ "$HOME" ] [ config.home.homeDirectory ]) config.home.sessionPath;
  zshPrependSessionPath = ''
    # macOS path_helper pushes system paths ahead of inherited PATH entries in login shells, so move sessionPath back to the front.
    typeset -U path PATH
    path=(${lib.escapeShellArgs sessionPathDirs} $path)
  '';
in
{
  xdg.configFile = {
    "fish/functions" = {
      source = ../../config/fish/functions;
      recursive = true;
    };
    "fish/completions/jj.fish" = {
      # Dynamic completion via bare `jj` so it resolves through PATH/mise and never pins a versioned install path.
      text = ''
        complete --keep-order --exclusive --command jj --arguments "(COMPLETE=fish jj -- (commandline --current-process --tokenize --cut-at-cursor) (commandline --current-token))"
      '';
      force = true;
    };
  } // lib.optionalAttrs hasSecrets {
    "shell/local-env.sh".text = posixSecretsInit;
  };

  home.activation.ensureSecretsDir = lib.mkIf hasSecrets (
    lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      run mkdir -p ${lib.escapeShellArg cfg.secretsDir}
      run chmod 700 ${lib.escapeShellArg cfg.secretsDir}
    ''
  );

  programs.fish = {
    enable = true;
    shellAbbrs = {
      ":q" = "exit"; cal = "cal -3 -w -m"; g = "git"; l1 = "ls -1A";
      rsup = "rustup update; cargo sweep --installed -r ~/src";
      vimup = "nvim +PlugClean +PlugInstall +PlugUpdate";
      tp = "trash"; t = "tmux"; v = "vim"; c = "cargo"; tn = "tmux-new"; pt = "polytoken-wrap";
      ptc = "polytoken-wrap continue"; ptn = "polytoken-wrap new";
      ptr = "polytoken-remote"; ptrc = "polytoken-remote continue"; ptrn = "polytoken-remote new";
      gl = "git log"; gs = "git status --short"; gss = "git status"; ga = "git add";
      gai = "git add --interactive"; gps = "git push"; gpl = "git pull"; gf = "git fetch";
      gc = "git commit --verbose"; gca = "git commit --all --verbose";
      gam = "git commit --all --verbose --amend"; gamn = "git commit --all --amend --no-edit";
      gdt = "git difftool"; gdtg = "git difftool --gui"; gmt = "git mergetool";
      gb = "git branch"; gbd = "git branch --delete"; gbdf = "git branch --delete --force";
      gco = "git checkout"; gcb = "git checkout -b"; gcB = "git checkout -B";
      gd = "git diff --stat"; gdd = "git diff"; gst = "git stash"; gre = "git remote";
      gr = "git reset"; grh = "git reset --hard"; grH = "git reset HEAD^";
      grb = "git rebase"; grbc = "git rebase --continue"; grba = "git rebase --abort";
      gpf = "git push --force-with-lease"; gfa = "git fetch --all --prune";
      gw = "git switch"; gwc = "git switch --create"; gcp = "git cherry-pick";
      gm = "git merge"; gmc = "git merge --continue"; gma = "git merge --abort"; grv = "git revert";
      jjgf = "jj git fetch"; jjgp = "jj git push";
      l = "eza"; ll = "eza -l"; la = "eza -la";
    };
    interactiveShellInit = ''
      bind \cz toggle_fg
      if command -q mise
        mise activate fish | source
      end
    '';
    shellInit = ''
      # macOS path_helper pushes system paths ahead of inherited PATH entries in login shells, so move sessionPath back to the front.
      fish_add_path --global --move --path ${lib.escapeShellArgs sessionPathDirs}
      set -l local_functions_dir $XDG_CONFIG_HOME/fish/functions/local
      if test -d "$local_functions_dir"
        set --prepend fish_function_path "$local_functions_dir"
      end
      if test -f "$HOME/.local/share/fish/machine.fish"
        source "$HOME/.local/share/fish/machine.fish"
      end
    '' + lib.optionalString hasSecrets ("\n" + fishSecretsInit + "\n");
  };

  programs.starship = {
    enable = true;
    enableFishIntegration = true;
    settings = {
      character = { success_symbol = "[\\$](bold green)"; error_symbol = "[\\$](bold red)"; };
      directory.fish_style_pwd_dir_length = 2;
      git_status.disabled = true; git_state.disabled = true; git_commit.disabled = true;
      git_metrics.disabled = true; git_branch.disabled = true; package.disabled = true;
      rust.disabled = true; python.disabled = true; java.disabled = true;
      docker_context.disabled = true; aws.disabled = true; gcloud.disabled = true;
      time = { format = "[$time]($style)"; disabled = false; };
      custom.vcs = {
        description = "current version control status";
        shell = [ "sh" ]; when = "true"; unsafe_no_escape = true; format = "$output";
        command = ''
          if output=$(jj log --revisions @ --no-graph --ignore-working-copy --color always --limit 1 --template '
            separate(" ",
              change_id.shortest(4), bookmarks, "|",
              concat(if(conflict, "💥"), if(divergent, "🚧"), if(hidden, "👻"), if(immutable, "🔒")),
              raw_escape_sequence("\x1b[1;32m") ++ if(empty, "(empty)"),
              raw_escape_sequence("\x1b[1;32m") ++ coalesce(truncate_end(29, description.first_line(), "…"), "(no description set)") ++ raw_escape_sequence("\x1b[0m"),
            )
          ' 2>/dev/null); then
            printf '\033[1;32m🥋 %s \033[0m' "$output"
          else
            output=$(STARSHIP_SHELL= STARSHIP_CONFIG="${../../config/starship-git.toml}" starship prompt)
            if [ -n "$output" ]; then
              printf '\033[1;32m%s\033[0m' "$output"
            fi
          fi
        '';
      };
    };
  };
  programs.atuin = {
    enable = true; enableFishIntegration = true;
    settings = {
      filter_mode_shell_up_key_binding = "directory"; enter_accept = true; search_mode = "daemon-fuzzy";
      sync.records = true; daemon = { enabled = true; autostart = true; }; ai.enabled = false;
    };
  };
  programs.fzf = {
    enable = true; enableFishIntegration = true;
    defaultCommand = "fd --type file --follow";
    fileWidget.command = "fd --type file --follow";
    defaultOptions = [ "--height 20%" ];
    historyWidget.command = "";
  };
  programs.zoxide = { enable = true; enableFishIntegration = true; };
  programs.direnv = { enable = true; nix-direnv.enable = true; };
  programs.bat = { enable = true; config = { pager = "less -FR"; style = "plain"; }; };

  home.file = {
    ".profile".text = ''
      [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
      [ -f "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh" ] && . "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh"
    '';
    # Source optional machine/work env hook for non-interactive zsh callers.
    ".zshenv".text = ''
      [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
      [ -f "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh" ] && . "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh"
      [ -r "$HOME/.config/shell/local-env.sh" ] && . "$HOME/.config/shell/local-env.sh"
      ${zshPrependSessionPath}
      if [ "''${ANTIGRAVITY_AGENT-}" = "1" ]; then
        export EDITOR=false
        export VISUAL=false
        export JJ_EDITOR=false
        export GIT_EDITOR=false
        export PAGER=cat
        export GIT_PAGER=cat
      fi
    '';
  } // lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin {
    ".zprofile".text = zshPrependSessionPath;
  };
}
