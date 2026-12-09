-- Map Shift+Enter to Alt+Enter so Polytoken inserts a newline even when
-- polytoken-wrap's Herdr callback env suppresses kitty keyboard enhancement.
rex.bind("shift+enter", "pane.send_key", { key = "alt+enter" })

-- Quick visual session/agent switcher in a centered floating layer.
rex.action({
  name = "rex_switcher",
  title = "Rex Quick Switcher",
  run = function()
    local view = rex.call("session.view", { session_id = rex.session_id })
    if view and view.windows then
      for _, w in ipairs(view.windows) do
        if w.window_id == view.active_window_id then
          for _, layer in ipairs(w.layers or {}) do
            if layer.kind == "floating" then
              for _, b in ipairs(layer.blocks or {}) do
                if b.label == "rex-switcher" then
                  rex.call("session.close_layer", {
                    session_id = rex.session_id,
                    layer_id = layer.layer_id,
                  })
                  return
                end
              end
            end
          end
        end
      end
    end

    local home = os.getenv("HOME") or ""
    local cmd = { home .. "/src/rex-switcher/target/release/rex-switcher" }
    if rex.block_id and rex.block_id ~= "" then
      table.insert(cmd, "--origin-block")
      table.insert(cmd, rex.block_id)
    end

    rex.call("session.new_layer", {
      session_id = rex.session_id,
      bounds = { 0.04, 0.04, 0.92, 0.92 },
      focus = true,
      layout = {
        block = {
          flavor = "com.superlogical.terminal.shell",
          label = "rex-switcher",
          options = {
            shell = "none",
            command = cmd,
            exit = { on_completion = true },
          },
        },
      },
    })
  end,
})
rex.bind("cmd+g", "rex_switcher")

-- Rex configuration: trust Polytoken resume commands reported via OSC 7577.
-- Uses polytoken-wrap with underscore-encoded session IDs because rex.match.id
-- currently allows only [A-Za-z0-9_], not hyphens.
rex.set("resume.trust.polytoken_wrap", {
  command = { "polytoken-wrap", "continue", rex.match.id },
  flags = {
    ["--sessions-dir"] = { "keep", values = 1 },
    ["--log-dir"] = { "keep", values = 1 },
    ["--config-dir"] = { "keep", values = 1 },
    ["--working-dir"] = { "keep", values = 1 },
    ["--accept-license-terms"] = "keep",
    ["--model"] = { "drop", values = 1 },
    ["--facet"] = { "drop", values = 1 },
    ["--prompt"] = { "drop", values = 1 },
    ["--skills-dir"] = { "drop", values = 1 },
    ["--facets-dir"] = { "drop", values = 1 },
    ["--subagents-dir"] = { "drop", values = 1 },
    ["--adventurously-auto-approve-plan"] = "drop",
  },
})
