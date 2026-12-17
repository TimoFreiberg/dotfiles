{ config, lib, pkgs, ... }:
{
  xdg.configFile = {
    "polytoken/hooks.json".source = ../../config/polytoken/hooks.json;
    "polytoken/skills".source = ../../agents/skills;
    "polytoken/themes".source = ../../config/polytoken/themes;
    "pi/agent/extensions/turn-diagnostics.ts".source = ../../agents/extensions/turn-diagnostics.ts;
    "pi/agent/extensions/local-context.ts".source = ../../agents/extensions/local-context.ts;
    "pi/agent/agents/general-purpose.md".source = ../../agents/agents/general-purpose.md;
    "pi/agent/skills".source = ../../agents/skills;
    "pi/agent/AGENTS.md".source = ../../config/polytoken/AGENTS.md;
    "rex/init.lua".source = ../../config/rex/init.lua;
  };
  xdg.dataFile = {
    "polytoken/AGENTS.md".source = ../../config/polytoken/data-AGENTS.md;
  };
  home.packages = with pkgs; [
    antigravity-cli
    claude-code
    codex
  ];
  home.file = let
    # Link skills individually so locally installed siblings can coexist.
    # Import the whole root so sibling links resolve through the store.
    skills = root: lib.filterAttrs (name: _: builtins.pathExists (root + "/${name}/SKILL.md"))
      (lib.mapAttrs (name: _: "${root}/${name}") (builtins.readDir root));
    shared = builtins.removeAttrs (skills ../../.agents/skills // skills ../../agents/skills) [ "polytoken-logs" ];
    installSkills = dir: lib.mapAttrs' (name: source:
      lib.nameValuePair "${dir}/${name}" { inherit source; }
    ) shared;
  in installSkills ".agents/skills" // installSkills ".claude/skills" // {
    ".gemini/config/hooks.json".text = builtins.toJSON {
      load-local-agent-context = {
        SessionStart = [
          {
            type = "command";
            command = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/load-local-agent-context.py\"";
          }
        ];
      };
      ensure-plan-task-on-plan = {
        PreInvocation = [
          {
            type = "command";
            command = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/ensure-plan-task-skill.py\"";
          }
        ];
      };
    };
    ".local/bin/delegate".source = pkgs.writeShellScript "delegate" ''
      export PATH="$PATH:$HOME/.nix-profile/bin:$HOME/.local/bin:${lib.makeBinPath [ pkgs.antigravity-cli pkgs.claude-code pkgs.codex ]}"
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
  # Polytoken ignores symlinks at ~/.config/polytoken/AGENTS.md, so copy it as a 0600 regular file.
  home.activation.materializePolytokenAgentsMd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run mkdir -p "${config.xdg.configHome}/polytoken"
    run rm -f "${config.xdg.configHome}/polytoken/AGENTS.md"
    run install -m 600 ${../../config/polytoken/AGENTS.md} "${config.xdg.configHome}/polytoken/AGENTS.md"
  '';
}
