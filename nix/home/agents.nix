{ config, lib, pkgs, ... }:
let
  loadLocalContextCmd = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/load-local-agent-context.py\"";
  ensurePlanTaskCmd = "${pkgs.python3}/bin/python3 \"${config.dotfiles.repoDir}/agents/hooks/ensure-plan-task-skill.py\"";
  codexLocalContextWrapper = "${config.home.homeDirectory}/.local/bin/agent-hook-local-context";
  codexPlanBriefWrapper = "${config.home.homeDirectory}/.local/bin/agent-hook-plan-brief";
  claudeHooks = {
    SessionStart = [
      {
        matcher = "";
        hooks = [
          {
            type = "command";
            command = loadLocalContextCmd;
          }
          {
            type = "command";
            command = ensurePlanTaskCmd;
          }
        ];
      }
    ];
    UserPromptSubmit = [
      {
        matcher = "";
        hooks = [
          {
            type = "command";
            command = ensurePlanTaskCmd;
          }
        ];
      }
    ];
  };
  # Codex trusts hooks by command hash in ~/.codex/config.toml, so point at
  # stable ~/.local/bin wrappers rather than Nix-store python3 paths.
  codexHooks = {
    SessionStart = [
      {
        matcher = "";
        hooks = [
          {
            type = "command";
            command = "\"${codexLocalContextWrapper}\" --require-codex-trust";
          }
          {
            type = "command";
            command = "\"${codexPlanBriefWrapper}\"";
          }
        ];
      }
    ];
    UserPromptSubmit = [
      {
        matcher = "";
        hooks = [
          {
            type = "command";
            command = "\"${codexPlanBriefWrapper}\"";
          }
        ];
      }
    ];
  };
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
    ".codex/hooks.json".text = builtins.toJSON {
      hooks = codexHooks;
    };
    ".local/bin/agent-hook-local-context".source = pkgs.writeShellScript "agent-hook-local-context" ''
      exec ${pkgs.python3}/bin/python3 "${config.dotfiles.repoDir}/agents/hooks/load-local-agent-context.py" "$@"
    '';
    ".local/bin/agent-hook-plan-brief".source = pkgs.writeShellScript "agent-hook-plan-brief" ''
      exec ${pkgs.python3}/bin/python3 "${config.dotfiles.repoDir}/agents/hooks/ensure-plan-task-skill.py" "$@"
    '';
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
  # Merge managed hooks into ~/.claude/settings.json as a regular file so Claude
  # Code can still persist machine-local settings (theme, plugins, etc.) and
  # unrelated local hooks alongside them.
  home.activation.mergeClaudeSettingsHooks = let
    managedHooks = pkgs.writeText "claude-hooks.json" (builtins.toJSON claudeHooks);
    mergeScript = pkgs.writeText "merge-claude-settings-hooks.py" ''
      import json, os, sys, tempfile

      MANAGED_MARKERS = (
          "load-local-agent-context.py",
          "ensure-plan-task-skill.py",
          "agent-hook-local-context",
          "agent-hook-plan-brief",
      )

      def is_managed_handler(handler):
          if not isinstance(handler, dict):
              return False
          cmd = handler.get("command")
          return isinstance(cmd, str) and any(m in cmd for m in MANAGED_MARKERS)

      def strip_managed(entries):
          kept = []
          for entry in entries:
              if not isinstance(entry, dict):
                  kept.append(entry)
                  continue
              handlers = entry.get("hooks")
              if not isinstance(handlers, list):
                  kept.append(entry)
                  continue
              remaining = [h for h in handlers if not is_managed_handler(h)]
              if remaining:
                  updated = dict(entry)
                  updated["hooks"] = remaining
                  kept.append(updated)
          return kept

      settings_path, hooks_path = sys.argv[1:3]
      with open(hooks_path, "r", encoding="utf-8") as f:
          managed_hooks = json.load(f)

      settings = {}
      if os.path.exists(settings_path):
          with open(settings_path, "r", encoding="utf-8") as f:
              loaded = json.load(f)
              if isinstance(loaded, dict):
                  settings = loaded

      hooks = settings.get("hooks")
      if not isinstance(hooks, dict):
          hooks = {}
      hooks = dict(hooks)
      for event, entries in managed_hooks.items():
          existing = hooks.get(event)
          preserved = strip_managed(existing) if isinstance(existing, list) else []
          hooks[event] = preserved + entries
      settings["hooks"] = hooks

      rendered = json.dumps(settings, indent=2) + "\n"
      if os.path.exists(settings_path) and not os.path.islink(settings_path):
          with open(settings_path, "r", encoding="utf-8") as f:
              if f.read() == rendered:
                  sys.exit(0)

      os.makedirs(os.path.dirname(settings_path), mode=0o700, exist_ok=True)
      fd, tmp = tempfile.mkstemp(dir=os.path.dirname(settings_path), prefix=".tmp-")
      try:
          with os.fdopen(fd, "w", encoding="utf-8") as f:
              f.write(rendered)
          os.chmod(tmp, 0o600)
          os.replace(tmp, settings_path)
      except Exception:
          if os.path.exists(tmp):
              os.unlink(tmp)
          raise
    '';
  in lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run ${pkgs.python3}/bin/python3 ${mergeScript} "${config.home.homeDirectory}/.claude/settings.json" ${managedHooks}
  '';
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
