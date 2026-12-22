# Dotfiles lint and check targets

# Run shell and fish linters
lint: lint-sh lint-fish

# Shellcheck bash/sh scripts
lint-sh:
    shellcheck bin/herdr-polytoken bin/jj-linearize scripts/update-agent-clis

# Check fish function formatting
lint-fish:
    fish_indent --check config/fish/functions/*.fish

# Check flake outputs and cross-platform Home Manager evaluation
nix-check:
    nix flake check
