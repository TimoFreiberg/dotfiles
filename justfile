# Dotfiles lint and check targets

# Run shell and fish linters
lint: lint-sh lint-fish

# Shellcheck bash/sh scripts
lint-sh:
    shellcheck bin/herdr-polytoken bin/jj-linearize nix/update-releases

# Check fish function formatting
lint-fish:
    fish_indent --check config/fish/functions/*.fish

# Check flake outputs and cross-platform Home Manager evaluation
nix-check:
    nix flake check

# Test the plan-view hook with a stub command (no Lavish session)
test-lavish-plan-view:
    node --test agents/hooks/test/lavish-plan-view.test.mjs
