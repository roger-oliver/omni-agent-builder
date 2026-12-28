#!/usr/bin/env bash
# Project-agnostic base VM bootstrap for Omni.
# Runs on the Debian 13 base VM as root (normally via `sudo -n bash -s -- ...`).
# Installs base tooling, OpenCode, and an Omni checkout; it never installs or
# references any project. No secrets, tokens, or private keys are embedded
# here; an optional Tailscale auth key is supplied at runtime as a temporary
# file path and deleted right after `tailscale up`.
set -euo pipefail

TARGET_USER=""
WORKSPACE_ROOT=""
OMNI_DIR=""
OMNI_SOURCE="local"
OMNI_REPO_URL=""
OMNI_REF="develop"
INSTALL_DOCKER="true"
OPENCODE_INSTALL_URL="https://opencode.ai/install"
OPENCODE_VERSION=""
EXTRA_PACKAGES=""
INSTALL_TAILSCALE="false"
TAILSCALE_INSTALL_URL="https://tailscale.com/install.sh"
TAILSCALE_AUTH_KEY_FILE=""
TAILSCALE_SSH="true"
PROVIDERS_FILE=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --user) TARGET_USER="$2"; shift 2 ;;
    --workspace-root) WORKSPACE_ROOT="$2"; shift 2 ;;
    --omni-dir) OMNI_DIR="$2"; shift 2 ;;
    --omni-source) OMNI_SOURCE="$2"; shift 2 ;;
    --omni-repo-url) OMNI_REPO_URL="$2"; shift 2 ;;
    --omni-ref) OMNI_REF="$2"; shift 2 ;;
    --docker) INSTALL_DOCKER="$2"; shift 2 ;;
    --opencode-install-url) OPENCODE_INSTALL_URL="$2"; shift 2 ;;
    --opencode-version) OPENCODE_VERSION="$2"; shift 2 ;;
    --extra-packages) EXTRA_PACKAGES="$2"; shift 2 ;;
    --tailscale) INSTALL_TAILSCALE="$2"; shift 2 ;;
    --tailscale-install-url) TAILSCALE_INSTALL_URL="$2"; shift 2 ;;
    --tailscale-auth-key-file) TAILSCALE_AUTH_KEY_FILE="$2"; shift 2 ;;
    --tailscale-ssh) TAILSCALE_SSH="$2"; shift 2 ;;
    --providers-file) PROVIDERS_FILE="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ -z "$TARGET_USER" ] || [ -z "$WORKSPACE_ROOT" ] || [ -z "$OMNI_DIR" ]; then
  echo "usage: omni-vm-bootstrap.sh --user U --workspace-root DIR --omni-dir DIR ..." >&2
  exit 2
fi
if ! id "$TARGET_USER" >/dev/null 2>&1; then
  echo "target user does not exist: $TARGET_USER" >&2
  exit 1
fi
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [ -z "$TARGET_HOME" ]; then
  echo "could not determine home for $TARGET_USER" >&2
  exit 1
fi

echo "[bootstrap] installing base packages"
export DEBIAN_FRONTEND=noninteractive
# First boot may still be running cloud-init's package upgrade. Wait for it
# and let apt wait on the dpkg lock instead of failing the bootstrap.
if command -v cloud-init >/dev/null 2>&1; then
  cloud-init status --wait || true
fi
APTC="apt-get -o DPkg::Lock::Timeout=600"
$APTC update
$APTC install -y --no-install-recommends \
  ca-certificates curl git jq unzip tmux make python3 sudo qemu-guest-agent \
  kitty-terminfo ncurses-term
if [ -n "${EXTRA_PACKAGES// /}" ]; then
  # shellcheck disable=SC2086
  $APTC install -y --no-install-recommends $EXTRA_PACKAGES
fi
systemctl enable --now qemu-guest-agent || true

if [ "$INSTALL_DOCKER" = "true" ]; then
  echo "[bootstrap] installing Docker"
  $APTC install -y --no-install-recommends docker.io docker-cli docker-compose
  systemctl enable --now docker || true
  usermod -aG docker "$TARGET_USER" || true
fi

if [ "$INSTALL_TAILSCALE" = "true" ]; then
  if command -v tailscale >/dev/null 2>&1; then
    echo "[bootstrap] Tailscale already installed"
  else
    echo "[bootstrap] installing Tailscale package"
    ts_tmp="$(mktemp)"
    curl -fsSL "$TAILSCALE_INSTALL_URL" -o "$ts_tmp"
    chmod 644 "$ts_tmp"
    sh "$ts_tmp"
    rm -f "$ts_tmp"
  fi
  if ! command -v tailscale >/dev/null 2>&1; then
    echo "[bootstrap] Tailscale installer finished but tailscale command is missing" >&2
    exit 1
  fi
  if [ -n "$TAILSCALE_AUTH_KEY_FILE" ]; then
    if [ ! -s "$TAILSCALE_AUTH_KEY_FILE" ]; then
      echo "[bootstrap] Tailscale auth key file is missing or empty" >&2
      exit 1
    fi
    if [ -n "$(tailscale ip -4 2>/dev/null | head -1)" ]; then
      echo "[bootstrap] Tailscale already connected; skipping tailscale up"
    else
      echo "[bootstrap] joining tailnet with the provided auth key"
      ts_up=(tailscale up --auth-key="file:$TAILSCALE_AUTH_KEY_FILE")
      if [ "$TAILSCALE_SSH" = "true" ]; then
        ts_up+=(--ssh)
      fi
      ts_ok=0
      for attempt in 1 2 3; do
        if "${ts_up[@]}"; then
          ts_ok=1
          break
        fi
        echo "[bootstrap] tailscale up attempt $attempt failed" >&2
        sleep 5
      done
      rm -f "$TAILSCALE_AUTH_KEY_FILE"
      if [ "$ts_ok" != "1" ]; then
        echo "[bootstrap] tailscale up failed; check the auth key and tailnet ACL" >&2
        exit 1
      fi
      echo "[bootstrap] Tailscale connected: $(tailscale ip -4 2>/dev/null | head -1)"
    fi
    rm -f "$TAILSCALE_AUTH_KEY_FILE"
  else
    echo "[bootstrap] Tailscale installed; owner must sign in and run: sudo tailscale up --ssh"
  fi
fi

echo "[bootstrap] creating workspace root $WORKSPACE_ROOT"
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" "$WORKSPACE_ROOT"

install_opencode() {
  if [ -z "$OPENCODE_INSTALL_URL" ]; then
    echo "[bootstrap] OpenCode install url empty; skipping"
    return
  fi
  local tmp
  tmp="$(mktemp)"
  curl -fsSL "$OPENCODE_INSTALL_URL" -o "$tmp"
  # The installer runs as TARGET_USER, so the root-owned temp file must be readable.
  chmod 644 "$tmp"
  if [ -n "$OPENCODE_VERSION" ]; then
    runuser -u "$TARGET_USER" -- env HOME="$TARGET_HOME" bash "$tmp" --version "$OPENCODE_VERSION"
  else
    runuser -u "$TARGET_USER" -- env HOME="$TARGET_HOME" bash "$tmp"
  fi
  rm -f "$tmp"
  local bin="$TARGET_HOME/.opencode/bin/opencode"
  local real="$TARGET_HOME/.opencode/bin/opencode.real"
  if [ -x "$bin" ] && ! grep -q "opencode-wrapper" "$bin" 2>/dev/null && [ ! -x "$real" ]; then
    mv "$bin" "$real"
  fi
  if [ -x "$real" ]; then
    if [ -f "$OMNI_DIR/scripts/opencode-wrapper.sh" ]; then
      install -m 755 -o "$TARGET_USER" -g "$TARGET_USER" "$OMNI_DIR/scripts/opencode-wrapper.sh" "$bin"
    fi
    ln -sf "$bin" /usr/local/bin/opencode
    echo "[bootstrap] OpenCode installed: $(runuser -u "$TARGET_USER" -- env HOME="$TARGET_HOME" "$real" --version 2>/dev/null || echo present)"
  else
    echo "[bootstrap] OpenCode installer finished but $real is missing" >&2
    exit 1
  fi
}
install_opencode

if [ "$OMNI_SOURCE" = "git" ]; then
  echo "[bootstrap] cloning Omni into $OMNI_DIR"
  if [ ! -d "$OMNI_DIR/.git" ]; then
    runuser -u "$TARGET_USER" -- env HOME="$TARGET_HOME" git clone --branch "$OMNI_REF" "$OMNI_REPO_URL" "$OMNI_DIR"
  fi
fi

if [ -d "$OMNI_DIR" ]; then
  chown -R "$TARGET_USER:$TARGET_USER" "$OMNI_DIR"
  if [ -f "$OMNI_DIR/scripts/install.sh" ]; then
    echo "[bootstrap] running Omni installer"
    runuser -u "$TARGET_USER" -- env HOME="$TARGET_HOME" bash "$OMNI_DIR/scripts/install.sh"
  fi
  GLOBAL_OPENCODE="$TARGET_HOME/.config/opencode"
  install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" "$GLOBAL_OPENCODE/agents" "$GLOBAL_OPENCODE/skills"
  if [ -d "$OMNI_DIR/.opencode/agent" ]; then
    cp -a "$OMNI_DIR/.opencode/agent/." "$GLOBAL_OPENCODE/agents/"
  fi
  if [ -d "$OMNI_DIR/.opencode/skills" ]; then
    cp -a "$OMNI_DIR/.opencode/skills/." "$GLOBAL_OPENCODE/skills/"
  fi
  chown -R "$TARGET_USER:$TARGET_USER" "$GLOBAL_OPENCODE"
  # Make the installed Omni tools available in non-interactive SSH sessions too.
  if [ -d "$TARGET_HOME/.local/bin" ]; then
    for tool in omni-vm omni-config omni-project omni-sync-env omni-open omni-deploy setup-omni setup-omni.fish omni-refresh-permissions; do
      if [ -e "$TARGET_HOME/.local/bin/$tool" ]; then
        ln -sf "$TARGET_HOME/.local/bin/$tool" "/usr/local/bin/$tool"
      fi
    done
  fi
  # Give the VM/project sandbox broad shell freedom while keeping main/prod
  # merge/deploy commands and the deny list gated. Agents are also stripped of
  # their per-agent V1 permission blocks, which OpenCode appends after global
  # and project rules (otherwise the old "*: ask" agent rule wins).
  if [ -f "$OMNI_DIR/opencode.json" ] && [ -f "$OMNI_DIR/config/opencode-sandbox-permissions.json" ]; then
    python3 - "$OMNI_DIR/opencode.json" "$OMNI_DIR/config/opencode-sandbox-permissions.json" "$GLOBAL_OPENCODE/opencode.json" "$GLOBAL_OPENCODE/opencode-sandbox-permissions.json" "$GLOBAL_OPENCODE/agents" "$OMNI_DIR/.opencode/agent" "$PROVIDERS_FILE" <<'PY'
import json, re, sys
from pathlib import Path
base = json.loads(Path(sys.argv[1]).read_text())
sandbox = json.loads(Path(sys.argv[2]).read_text())
legacy = base.get("provider") or base.get("providers") or {}
base.pop("permission", None)
base.pop("provider", None)
providers_file = Path(sys.argv[7]) if sys.argv[7] else None
if providers_file and providers_file.is_file():
    pdoc = json.loads(providers_file.read_text())
    if isinstance(pdoc.get("providers"), dict):
        base["providers"] = pdoc["providers"]
    defaults = pdoc.get("defaults") or {}
    for key in ("default_agent", "model", "small_model"):
        if defaults.get(key):
            base[key] = defaults[key]
else:
    if isinstance(legacy, dict):
        for prov in legacy.values():
            if not isinstance(prov, dict):
                continue
            for model in (prov.get("models") or {}).values():
                if isinstance(model, dict) and isinstance(model.get("limit"), dict):
                    model["limit"].setdefault("input", model["limit"].get("context", 1048576))
        oc = legacy.get("opencode")
        if isinstance(oc, dict):
            models = oc.setdefault("models", {})
            entry = models.setdefault("deepseek-v4.1-flash", {"name": "DeepSeek V4.1 Flash"})
            entry["limit"] = {"context": 1048576, "input": 1048576, "output": 393216}
        base["providers"] = legacy
base.update(sandbox)
Path(sys.argv[3]).write_text(json.dumps(base, indent=2) + "\n")
Path(sys.argv[4]).write_text(json.dumps(sandbox, indent=2) + "\n")

def strip_agent_permissions(directory: Path) -> None:
    if not directory.is_dir():
        return
    for path in directory.glob("*.md"):
        text = path.read_text()
        if not text.startswith("---"):
            continue
        parts = text.split("---", 2)
        if len(parts) != 3:
            continue
        lines = parts[1].splitlines()
        out = []
        i = 0
        while i < len(lines):
            if re.match(r"^permission:\s*$", lines[i]):
                i += 1
                while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                    i += 1
                continue
            out.append(lines[i])
            i += 1
        path.write_text(parts[0] + "---" + "\n".join(out).rstrip("\n") + "\n---" + parts[2])

strip_agent_permissions(Path(sys.argv[5]))
strip_agent_permissions(Path(sys.argv[6]))
PY
    chown "$TARGET_USER:$TARGET_USER" "$GLOBAL_OPENCODE/opencode.json" "$GLOBAL_OPENCODE/opencode-sandbox-permissions.json"
    chmod 644 "$GLOBAL_OPENCODE/opencode.json" "$GLOBAL_OPENCODE/opencode-sandbox-permissions.json"
    echo "[bootstrap] wrote permissive V2 VM OpenCode config from provider/sandbox configuration and stripped agent permission blocks"
  fi
  if [ -f "$TARGET_HOME/.bashrc" ] && ! grep -q 'HOME/.local/bin' "$TARGET_HOME/.bashrc"; then
    printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$TARGET_HOME/.bashrc"
    chown "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/.bashrc"
  fi
  # Make plain `opencode` load the project env and use an environment-aware
  # private server. The OpenCode installer puts ~/.opencode/bin ahead of
  # /usr/local/bin in PATH, so the wrapper must replace that entry point too.
  if [ -f "$GLOBAL_OPENCODE/opencode-wrapper.sh" ] && [ -x "$TARGET_HOME/.opencode/bin/opencode.real" ]; then
    install -m 755 -o "$TARGET_USER" -g "$TARGET_USER" "$GLOBAL_OPENCODE/opencode-wrapper.sh" "$TARGET_HOME/.opencode/bin/opencode"
    ln -sf "$TARGET_HOME/.opencode/bin/opencode" /usr/local/bin/opencode
    echo "[bootstrap] installed opencode wrapper at $TARGET_HOME/.opencode/bin/opencode (PATH-first)"
  fi
else
  echo "[bootstrap] Omni directory not found: $OMNI_DIR" >&2
  exit 1
fi

cat <<EOF
[bootstrap] done
  user:          $TARGET_USER
  workspace:     $WORKSPACE_ROOT
  omni checkout: $OMNI_DIR
  next: supply OpenCode/model credentials through your operator secret store
        and configure projects separately from the VM config.
EOF
