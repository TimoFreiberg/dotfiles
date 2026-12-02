-- Map Shift+Enter to Alt+Enter so Polytoken inserts a newline even when
-- polytoken-wrap's Herdr callback env suppresses kitty keyboard enhancement.
rex.bind("shift+enter", "pane.send_key", { key = "alt+enter" })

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
