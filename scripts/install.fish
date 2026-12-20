#!/usr/bin/env fish
# Omni Agent Builder - Global Installer (fish)
# Installs the setup-omni scripts so they are available on PATH from any shell.
#
# Usage:
#   git clone <repo-url> omni-agent-builder
#   cd omni-agent-builder && ./scripts/install.fish
#
# Installs to:
#   ~/.config/opencode/setup-omni-project.sh
#   ~/.config/opencode/setup-omni-project.fish
#   ~/.config/opencode/omni-init.py
#   ~/.config/opencode/omni-set-tiers.py
#   ~/.config/opencode/omni-tier-agents.json
#   ~/.config/opencode/omni-refresh-permissions.py
#   ~/.config/opencode/autonomy-map.json
#   ~/.config/opencode/instructions/repo-registry.schema.json  (if missing)
#   ~/.local/bin/setup-omni        -> setup-omni-project.sh
#   ~/.local/bin/setup-omni.fish   -> setup-omni-project.fish
#   ~/.local/bin/omni-init         -> omni-init.py
#   ~/.local/bin/omni-set-tiers    -> omni-set-tiers.py
#   ~/.local/bin/omni-refresh-permissions -> omni-refresh-permissions.py

function print_info
    set_color blue; echo -n "[i] "; set_color normal; echo $argv
end
function print_success
    set_color green; echo -n "[✓] "; set_color normal; echo $argv
end
function print_warning
    set_color yellow; echo -n "[!] "; set_color normal; echo $argv
end
function print_error
    set_color red; echo -n "[✗] "; set_color normal; echo $argv
end

set REPO_DIR (dirname (dirname (status --current-filename)))
set REPO_DIR (cd $REPO_DIR; and pwd)
set DEST "$HOME/.config/opencode"
set BIN_DIR "$HOME/.local/bin"

set_color blue; echo "═══ Omni Agent Builder - Global Install ═══"; set_color normal
echo ""
print_info "Repo: $REPO_DIR"

# Validate source files exist
for f in setup-omni-project.sh setup-omni-project.fish omni-init.py omni-set-tiers.py omni-tier-agents.json omni-refresh-permissions.py autonomy-map.json
    if not test -f "$REPO_DIR/scripts/$f"
        print_error "Missing: $REPO_DIR/scripts/$f"
        exit 1
    end
end

# Install scripts
mkdir -p "$DEST" "$BIN_DIR"
install -m 755 "$REPO_DIR/scripts/setup-omni-project.sh"  "$DEST/setup-omni-project.sh"
install -m 755 "$REPO_DIR/scripts/setup-omni-project.fish" "$DEST/setup-omni-project.fish"
print_success "Installed setup-omni-project.sh  -> $DEST/"
print_success "Installed setup-omni-project.fish -> $DEST/"

# Install schema (do not overwrite an existing customized copy)
set SCHEMA_SRC "$REPO_DIR/.omni/repo-registry.schema.json"
set SCHEMA_DST "$DEST/instructions/repo-registry.schema.json"
if test -f "$SCHEMA_SRC"
    if test -f "$SCHEMA_DST"
        print_info "Schema already exists, keeping: $SCHEMA_DST"
    else
        mkdir -p "$DEST/instructions"
        install -m 644 "$SCHEMA_SRC" "$SCHEMA_DST"
        print_success "Installed repo-registry.schema.json -> $DEST/instructions/"
    end
else
    print_warning "No schema found at $SCHEMA_SRC (skipped)"
end

# Permission generator + canonical map
install -m 755 "$REPO_DIR/scripts/omni-refresh-permissions.py" "$DEST/omni-refresh-permissions.py"
install -m 644 "$REPO_DIR/scripts/autonomy-map.json" "$DEST/autonomy-map.json"
ln -sfn "$DEST/omni-refresh-permissions.py" "$BIN_DIR/omni-refresh-permissions"
print_success "Installed omni-refresh-permissions + autonomy-map.json"

# Project bootstrap + per-project tiers
install -m 755 "$REPO_DIR/scripts/omni-init.py" "$DEST/omni-init.py"
install -m 755 "$REPO_DIR/scripts/omni-set-tiers.py" "$DEST/omni-set-tiers.py"
install -m 644 "$REPO_DIR/scripts/omni-tier-agents.json" "$DEST/omni-tier-agents.json"
ln -sfn "$DEST/omni-init.py" "$BIN_DIR/omni-init"
ln -sfn "$DEST/omni-set-tiers.py" "$BIN_DIR/omni-set-tiers"
print_success "Installed omni-init + omni-set-tiers + omni-tier-agents.json"

# PATH entry points
ln -sfn "$DEST/setup-omni-project.sh"   "$BIN_DIR/setup-omni"
ln -sfn "$DEST/setup-omni-project.fish" "$BIN_DIR/setup-omni.fish"
print_success "Linked $BIN_DIR/setup-omni"
print_success "Linked $BIN_DIR/setup-omni.fish"
print_success "Linked $BIN_DIR/omni-init"
print_success "Linked $BIN_DIR/omni-set-tiers"

# PATH check
if contains -- "$BIN_DIR" $PATH
    print_success "\$HOME/.local/bin is on PATH"
else
    print_warning "\$HOME/.local/bin is NOT on PATH"
    echo "       Add to your shell profile:"
    echo "         bash/zsh:  export PATH=\"\$HOME/.local/bin:\$PATH\""
    echo "         fish:      fish_add_path \$HOME/.local/bin"
end

echo ""
print_success "Install complete!"
echo ""
echo "Usage (from any project directory):"
echo "  omni-init             # bootstrap a project on a ready base VM (dry-run default)"
echo "  omni-set-tiers        # copy/refresh project agents and apply .omni/tiers.json"
echo "  setup-omni            # legacy registry setup (bash/zsh)"
echo "  setup-omni.fish       # legacy registry setup (fish)"
echo ""
