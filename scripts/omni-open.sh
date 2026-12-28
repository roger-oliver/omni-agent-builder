#!/usr/bin/env bash
# omni-open.sh — start OpenCode for a project with its .omni-local/env loaded.
#
# Usage:
#   omni-open [project-dir] [opencode args...]
#
# Runs OpenCode with --standalone so it uses a private server process that
# inherits the project's environment (the shared background service may have
# been started without the project's API keys). Secrets are loaded into the
# child process environment only and are never printed.
set -euo pipefail

target_dir="$PWD"
if [ "$#" -gt 0 ] && { [ -d "$1" ] || [ -f "$1/.omni-local/env" ]; }; then
  target_dir="$1"
  shift
fi
target_dir="$(cd "$target_dir" && pwd)"

env_file="$target_dir/.omni-local/env"
if [ -f "$env_file" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$env_file"
  set +a
else
  echo "omni-open: warning: $env_file not found; run omni-sync-env.py push first" >&2
fi

cd "$target_dir"
exec opencode --standalone "$@"
