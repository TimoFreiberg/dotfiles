{ config, lib, ... }:
{
  xdg.configFile."fish/functions" = {
    # path: flake inputs include gitignored files, so exclude functions/local/ to keep machine-local functions out of the Nix store.
    source = builtins.path {
      path = ../../config/fish/functions;
      name = "fish-functions";
      filter = path: _: baseNameOf path != "local";
    };
    recursive = true;
  };

  programs.fish = {
    enable = true;
    shellAbbrs = {
      ":q" = "exit"; cal = "cal -3 -w -m"; g = "git"; l1 = "ls -1A";
      rsup = "rustup update; cargo sweep --installed -r ~/src";
      vimup = "nvim +PlugClean +PlugInstall +PlugUpdate";
      tp = "trash"; t = "tmux"; v = "vim"; c = "cargo"; tn = "tmux-new"; pt = "polytoken-wrap";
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
    '';
    shellInit = ''
      # macOS path_helper pushes system paths ahead of inherited PATH entries in login shells, so move sessionPath back to the front.
      fish_add_path --global --move --path ${lib.escapeShellArgs (map (lib.replaceStrings [ "$HOME" ] [ config.home.homeDirectory ]) config.home.sessionPath)}
      set -l local_functions_dir $XDG_CONFIG_HOME/fish/functions/local
      if test -d "$local_functions_dir"
        set --prepend fish_function_path "$local_functions_dir"
      end
      if test -f "$HOME/.local/share/fish/machine.fish"
        source "$HOME/.local/share/fish/machine.fish"
      end
      if test -f "$HOME/.local/share/fish/secrets.fish"
        source "$HOME/.local/share/fish/secrets.fish"
      end
    '';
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

  home.file.".profile".text = ''
    [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
    [ -f "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh" ] && . "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh"
  '';
  # Export simple 'set -gx NAME VALUE' entries from secrets.fish for non-interactive zsh callers.
  home.file.".zshenv".text = ''
    [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
    typeset -U path PATH
    [ -f "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh" ] && . "${config.home.profileDirectory}/etc/profile.d/hm-session-vars.sh"
    if [[ -r "$HOME/.local/share/fish/secrets.fish" ]]; then
      while read -r __k __f __n __v; do
        [[ $__k == set && -n $__n ]] || continue
        __v=''${__v#[\"\']}; __v=''${__v%[\"\']}
        export "$__n=$__v"
      done < "$HOME/.local/share/fish/secrets.fish"
      unset __k __f __n __v
    fi
  '';
}
