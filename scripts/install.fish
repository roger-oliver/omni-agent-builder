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
#   ~/.config/opencode/omni-vm.py
#   ~/.config/opencode/omni-vm-bootstrap.sh
#   ~/.config/opencode/omni-config.py
#   ~/.config/opencode/instructions/repo-registry.schema.json  (if missing)
#   ~/.local/bin/setup-omni        -> setup-omni-project.sh
#   ~/.local/bin/setup-omni.fish   -> setup-omni-project.fish
#   ~/.local/bin/omni-vm           -> omni-vm.py
#   ~/.local/bin/omni-config       -> omni-config.py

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
for f in setup-omni-project.sh setup-omni-project.fish omni-vm.py omni-vm-bootstrap.sh omni-config.py omni-project.py omni-sync-env.py omni-open.sh opencode-wrapper.sh omni-deploy.py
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

# Project-agnostic base VM provisioning
install -m 755 "$REPO_DIR/scripts/omni-vm.py" "$DEST/omni-vm.py"
install -m 755 "$REPO_DIR/scripts/omni-vm-bootstrap.sh" "$DEST/omni-vm-bootstrap.sh"
install -m 755 "$REPO_DIR/scripts/omni-config.py" "$DEST/omni-config.py"
install -m 755 "$REPO_DIR/scripts/omni-project.py" "$DEST/omni-project.py"
install -m 755 "$REPO_DIR/scripts/omni-sync-env.py" "$DEST/omni-sync-env.py"
install -m 755 "$REPO_DIR/scripts/omni-open.sh" "$DEST/omni-open.sh"
install -m 755 "$REPO_DIR/scripts/opencode-wrapper.sh" "$DEST/opencode-wrapper.sh"
install -m 755 "$REPO_DIR/scripts/omni-deploy.py" "$DEST/omni-deploy.py"
install -m 644 "$REPO_DIR/config/opencode-sandbox-permissions.json" "$DEST/opencode-sandbox-permissions.json"
print_success "Installed omni-vm.py + omni-vm-bootstrap.sh + omni-config.py + omni-project.py + omni-sync-env.py + sandbox permissions"

# PATH entry points
ln -sfn "$DEST/setup-omni-project.sh"   "$BIN_DIR/setup-omni"
ln -sfn "$DEST/setup-omni-project.fish" "$BIN_DIR/setup-omni.fish"
ln -sfn "$DEST/omni-vm.py" "$BIN_DIR/omni-vm"
ln -sfn "$DEST/omni-config.py" "$BIN_DIR/omni-config"
ln -sfn "$DEST/omni-project.py" "$BIN_DIR/omni-project"
ln -sfn "$DEST/omni-sync-env.py" "$BIN_DIR/omni-sync-env"
ln -sfn "$DEST/omni-open.sh" "$BIN_DIR/omni-open"
ln -sfn "$DEST/omni-deploy.py" "$BIN_DIR/omni-deploy"
print_success "Linked $BIN_DIR/setup-omni"
print_success "Linked $BIN_DIR/setup-omni.fish"
print_success "Linked $BIN_DIR/omni-vm"
print_success "Linked $BIN_DIR/omni-config"
print_success "Linked $BIN_DIR/omni-project"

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
echo "  omni-config init-vm | init-project <slug> | validate"
echo "  omni-project validate|plan|apply --config <project.json>"
echo "  omni-sync-env push --project-config <project.json>"
echo "  omni-vm validate|plan|apply --config <omni-vm.json>"
echo "  setup-omni            # bash/zsh"
echo "  setup-omni.fish       # fish"
echo ""
