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
  home.file = {
    ".agents/skills/agy-orchestrator".source = ../../agents/agy-skills/agy-orchestrator;
    ".agents/skills/jj".source = ../../agents/skills/jj;
    ".agents/skills/jj-workspaces".source = ../../agents/skills/jj-workspaces;
    ".agents/skills/jj-resolve-conflicts".source = ../../agents/skills/jj-resolve-conflicts;
  };
  # Polytoken ignores symlinks at ~/.config/polytoken/AGENTS.md, so copy it as a 0600 regular file.
  home.activation.materializePolytokenAgentsMd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run mkdir -p "${config.xdg.configHome}/polytoken"
    run rm -f "${config.xdg.configHome}/polytoken/AGENTS.md"
    run install -m 600 ${../../config/polytoken/AGENTS.md} "${config.xdg.configHome}/polytoken/AGENTS.md"
  '';
}
