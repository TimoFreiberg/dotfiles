{ config, lib, pkgs, ... }:
let
  appFiles = [
    "programs.json" "layouts/workspace-tasks.json" "polytoken-icons/polytoken.webp"
    "mods/task-tree/agent-logic.js" "mods/task-tree/artifact-logic.js"
    "mods/task-tree/main.js" "mods/task-tree/mod.json"
    "mods/task-tabs/main.js" "mods/task-tabs/mod.json"
    "mods/task-agents/main.js" "mods/task-agents/mod.json"
    "mods/task-artifacts/main.js" "mods/task-artifacts/mod.json"
    "mods/workspace-tree/main.js" "mods/workspace-tree/mod.json"
    "mods/workspace-new/main.js" "mods/workspace-new/mod.json"
  ];
  appConfig = lib.genAttrs (map (name: "herdr-app/${name}") appFiles) (name: {
    source = ../../config + "/${name}";
  });
in {
  xdg.configFile = appConfig // {
    "polytoken/hooks.json".source = ../../config/polytoken/hooks.json;
    "polytoken/skills".source = ../../agents/skills;
    "pi/agent/extensions/turn-diagnostics.ts".source = ../../agents/extensions/turn-diagnostics.ts;
    "pi/agent/extensions/local-context.ts".source = ../../agents/extensions/local-context.ts;
    "pi/agent/agents/general-purpose.md".source = ../../agents/agents/general-purpose.md;
    "pi/agent/skills".source = ../../agents/skills;
    "pi/agent/AGENTS.md".source = ../../config/polytoken/AGENTS.md;
    "herdr/config.toml".text = ''
      onboarding = false
      [theme]
      name = "dracula"
      auto_switch = false
      [ui]
      prompt_new_tab_name = false
      pane_gaps = false
      [ui.toast]
      delivery = "system"
      [terminal]
      default_shell = "fish"
    '';
    "herdr-core/config.toml".source = (pkgs.formats.toml { }).generate "herdr-core-config.toml" {
      shell = [ (lib.getExe config.programs.fish.package) ];
    };
    # Herdr mods cannot import outside their own directory, so link task-tree's shared helpers into sibling mods.
    "herdr-app/mods/task-tabs/agent-logic.js".source = ../../config/herdr-app/mods/task-tree/agent-logic.js;
    "herdr-app/mods/task-agents/agent-logic.js".source = ../../config/herdr-app/mods/task-tree/agent-logic.js;
    "herdr-app/mods/task-artifacts/artifact-logic.js".source = ../../config/herdr-app/mods/task-tree/artifact-logic.js;
    "herdr-app/keys.json" = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin { source = ../../config/herdr-app/keys.json; };
    "lavish-kit/config.json".text = builtins.toJSON { createPr = [ "fish" "-c" "jprc $argv" "--" ]; };
    "rex/init.lua".source = ../../config/rex/init.lua;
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
