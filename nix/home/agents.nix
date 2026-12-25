{ config, lib, pkgs, ... }:
let
  loadLocalContextCmd = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/load-local-agent-context.py\"";
  ensurePlanTaskCmd = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/ensure-plan-task-skill.py\"";
in
{
  xdg.configFile = {
    "polytoken/hooks.json".text = builtins.toJSON [
      {
        name = "load-local-agent-context-at-start";
        event = "session_start";
        handler.bash = loadLocalContextCmd;
      }
      {
        name = "load-local-agent-context-after-clear";
        event = "post_clear";
        handler.bash = loadLocalContextCmd;
      }
      {
        name = "load-local-agent-context-after-compaction";
        event = "post_compaction";
        handler.bash = loadLocalContextCmd;
      }
      {
        name = "ensure-plan-task-on-turn";
        event = "pre_model_turn";
        handler.bash = ensurePlanTaskCmd;
      }
      {
        name = "track-plan-task-skill-load";
        event = "pre_tool_use";
        matcher = "skill";
        handler.bash = ensurePlanTaskCmd;
      }
      {
        name = "require-plan-task-before-write-plan";
        event = "pre_tool_use";
        matcher = "write_plan";
        handler.bash = ensurePlanTaskCmd;
      }
      {
        name = "track-plan-task-user-ref";
        event = "pre_user_prompt";
        handler.bash = ensurePlanTaskCmd;
      }
      {
        name = "reset-plan-task-after-clear";
        event = "post_clear";
        handler.bash = ensurePlanTaskCmd;
      }
      {
        name = "reset-plan-task-after-compaction";
        event = "post_compaction";
        handler.bash = ensurePlanTaskCmd;
      }
    ];
    "polytoken/skills".source = ../../agents/skills;
    "polytoken/themes".source = ../../config/polytoken/themes;
    "pi/agent/agents/general-purpose.md".source = ../../agents/agents/general-purpose.md;
    "pi/agent/skills".source = ../../agents/skills;
    "pi/agent/AGENTS.md".source = ../../config/polytoken/AGENTS.md;
    "rex/init.lua".source = ../../config/rex/init.lua;
  };
  xdg.dataFile = {
    "polytoken/AGENTS.md".source = ../../config/polytoken/data-AGENTS.md;
  };
  home.file = let
    # Link skills individually so locally installed siblings can coexist.
    # Import the whole root so sibling links resolve through the store.
    skills = root: lib.filterAttrs (name: _: builtins.pathExists (root + "/${name}/SKILL.md"))
      (lib.mapAttrs (name: _: "${root}/${name}") (builtins.readDir root));
    allSkills = skills ../../agents/skills;
    installSkills = dir: exclude:
      lib.mapAttrs' (name: source:
        lib.nameValuePair "${dir}/${name}" { inherit source; }
      ) (builtins.removeAttrs allSkills exclude);
  in installSkills ".agents/skills" [ "polytoken-logs" "lavish" ]
  // installSkills ".claude/skills" [ "polytoken-logs" ] // {
    ".gemini/config/hooks.json".text = builtins.toJSON {
      load-local-agent-context = {
        SessionStart = [
          {
            type = "command";
            command = loadLocalContextCmd;
          }
        ];
      };
      ensure-plan-task-on-plan = {
        PreInvocation = [
          {
            type = "command";
            command = ensurePlanTaskCmd;
          }
        ];
      };
    };
    ".gemini/config/AGENTS.md".source = ../../config/polytoken/AGENTS.md;
    ".claude/CLAUDE.md".source = ../../config/polytoken/AGENTS.md;
    ".codex/AGENTS.md".source = ../../config/polytoken/AGENTS.md;
    ".gemini/config/plugins/jj-diff".source =
      config.lib.file.mkOutOfStoreSymlink "${config.dotfiles.repoDir}/agents/plugins/jj-diff";
    ".local/bin/delegate".source = pkgs.writeShellScript "delegate" ''
      export PATH="$PATH:$HOME/.nix-profile/bin:$HOME/.local/bin"
      exec ${pkgs.python3}/bin/python3 "${config.dotfiles.repoDir}/bin/delegate" "$@"
    '';
  };
  # Seed once. Model availability and group order belong to this machine.
  home.activation.seedDelegate = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    target="${config.xdg.configHome}/delegate/config.json"
    if [ ! -e "$target" ]; then
      run mkdir -p "$(dirname "$target")"
      run install -m 600 ${../../agents/delegate.example.json} "$target"
    fi
  '';
  # Install agy via its official installer when absent from ~/.local/bin (claude and codex are managed by mise).
  home.activation.installAgentClis = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    PATH="$HOME/.local/bin:$HOME/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${lib.makeBinPath [ pkgs.bash pkgs.coreutils pkgs.curl pkgs.gnugrep pkgs.gnused pkgs.gnutar pkgs.gzip pkgs.jq pkgs.zstd ]}:$PATH" \
      $DRY_RUN_CMD ${pkgs.bash}/bin/bash ${../../scripts/update-agent-clis} --install-only || \
      echo "warning: agent CLI installer failed (will retry on next switch/update)" >&2
  '';
  # Polytoken ignores symlinks at ~/.config/polytoken/AGENTS.md, so copy it as a 0600 regular file.
  home.activation.materializePolytokenAgentsMd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run mkdir -p "${config.xdg.configHome}/polytoken"
    run rm -f "${config.xdg.configHome}/polytoken/AGENTS.md"
    run install -m 600 ${../../config/polytoken/AGENTS.md} "${config.xdg.configHome}/polytoken/AGENTS.md"
  '';
}
