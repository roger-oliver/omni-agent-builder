#!/usr/bin/env bash
# opencode-wrapper.sh — load the nearest project .omni-local/env and start
# OpenCode with an environment-aware standalone server.
#
# Installed as /usr/local/bin/opencode by the Omni VM bootstrap so plain
# `opencode` works with the project's provider API keys and 1M-context models.
set -euo pipefail

real_bin="$HOME/.opencode/bin/opencode.real"
if [ ! -x "$real_bin" ]; then
  echo "opencode-wrapper: real opencode binary not found at $real_bin" >&2
  exit 1
fi

dir="$PWD"
env_file=""
while :; do
  if [ -f "$dir/.omni-local/env" ]; then
    env_file="$dir/.omni-local/env"
    break
  fi
  [ "$dir" = "/" ] && break
  dir="$(dirname "$dir")"
done
if [ -n "$env_file" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$env_file"
  set +a
fi

for arg in "$@"; do
  if [ "$arg" = "--standalone" ]; then
    exec "$real_bin" "$@"
  fi
done

case "${1:-}" in
  upgrade|uninstall|service|auth|plugin|mcp|debug|session|stats)
    exec "$real_bin" "$@"
    ;;
  *)
    exec "$real_bin" --standalone "$@"
    ;;
esac
