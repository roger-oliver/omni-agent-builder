#!/usr/bin/env python3
"""Push operator secrets into the project's remote env file and .omni-local/env.

Run on the operator machine. Credentials are read from the local process
environment or a local source file referenced by the project config; values are
streamed over SSH stdin and never printed.

Usage:
    omni-sync-env.py push --project-config ~/.config/omni/projects/<slug>.json \
        [--vm-config ~/.config/omni/omni-vm.json] [--source process|file] \
        [--source-file PATH] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_REQUIRED = ["OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY", "GITHUB_TOKEN"]
DEFAULT_OPTIONAL = ["XIAOMI_MIMO_API_KEY"]


class SyncError(Exception):
    pass


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError as exc:
        raise SyncError(f"config not found: {path}") from exc
    except Exception as exc:  # noqa: BLE001
        raise SyncError(f"invalid JSON {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SyncError(f"config root must be an object: {path}")
    return data


def parse_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def collect_values(project: dict[str, Any], source: str, source_file: str | None) -> dict[str, str]:
    secrets = project.get("secrets") or {}
    required = secrets.get("required_env") or DEFAULT_REQUIRED
    optional = secrets.get("optional_env") or DEFAULT_OPTIONAL
    if source == "auto":
        cfg_source = secrets.get("source_file")
        if cfg_source and Path(str(cfg_source)).expanduser().is_file():
            source = "file"
            source_file = source_file or str(cfg_source)
        else:
            source = "process"
    if source == "file":
        path_raw = source_file or secrets.get("source_file")
        if not path_raw:
            raise SyncError("--source file requires --source-file or secrets.source_file")
        path = Path(str(path_raw)).expanduser()
        if not path.is_file():
            raise SyncError(f"source env file not found: {path}")
        values = parse_env(path)
    else:
        values = {k: v for k, v in os.environ.items() if k in set(required + optional)}
    missing = [k for k in required if not values.get(k)]
    if missing:
        raise SyncError("missing required environment values: " + ", ".join(missing))
    selected = {k: values[k] for k in required + optional if values.get(k)}
    # OpenCode 2.x built-in OpenCode Zen uses OPENCODE_API_KEY; Omni's
    # historical env name is OPENCODE_ZEN_API_KEY. Keep both in the env file.
    if selected.get("OPENCODE_ZEN_API_KEY") and not selected.get("OPENCODE_API_KEY"):
        selected["OPENCODE_API_KEY"] = selected["OPENCODE_ZEN_API_KEY"]
    if selected.get("OPENCODE_API_KEY") and not selected.get("OPENCODE_ZEN_API_KEY"):
        selected["OPENCODE_ZEN_API_KEY"] = selected["OPENCODE_API_KEY"]
    return selected


def env_content(values: dict[str, str]) -> bytes:
    lines = [f"{key}={shlex.quote(value)}" for key, value in values.items()]
    return ("\n".join(lines) + "\n").encode()


def remote_home(vm: dict[str, Any]) -> str:
    ssh_cfg = vm.get("ssh") or {}
    user = ssh_cfg.get("user") or (vm.get("vm") or {}).get("cloud_init", {}).get("user") or "root"
    if user == "root":
        return "/root"
    return f"/home/{user}"


def expand_remote(path: str, vm: dict[str, Any]) -> str:
    if path == "~":
        return remote_home(vm)
    if path.startswith("~/"):
        return remote_home(vm) + "/" + path[2:]
    if not path.startswith("/"):
        raise SyncError(f"remote path must be absolute or start with ~/: {path}")
    return path


def ssh_command(vm: dict[str, Any], host: str) -> list[str]:
    ssh_cfg = vm.get("ssh") or {}
    vm_ci = (vm.get("vm") or {}).get("cloud_init", {})
    user = ssh_cfg.get("user") or vm_ci.get("user") or "debian"
    port = str(ssh_cfg.get("port", 22))
    known = Path(str(ssh_cfg.get("known_hosts_path", "~/.ssh/known_hosts.omni"))).expanduser()
    known.parent.mkdir(parents=True, exist_ok=True)
    opts = [
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", f"UserKnownHostsFile={known}",
    ]
    if ssh_cfg.get("use_agent", True):
        pub = ssh_cfg.get("public_key_path") or vm_ci.get("ssh_public_key_path")
        if not pub:
            raise SyncError("ssh.public_key_path is not configured")
        opts += ["-o", "IdentitiesOnly=yes", "-i", str(Path(str(pub)).expanduser())]
    else:
        priv = ssh_cfg.get("private_key_path")
        if not priv:
            raise SyncError("ssh.private_key_path is required when ssh.use_agent is false")
        opts += ["-o", "IdentitiesOnly=yes", "-i", str(Path(str(priv)).expanduser())]
    return ["ssh", *opts, "-p", port, f"{user}@{host}"]


def push(project: dict[str, Any], vm: dict[str, Any], values: dict[str, str], dry_run: bool) -> tuple[str, str]:
    slug = project.get("project")
    if not isinstance(slug, str) or not slug:
        raise SyncError("project slug missing")
    secrets = project.get("secrets") or {}
    secrets_file = expand_remote(
        str(secrets.get("env_file") or f"~/.config/omni/secrets/{slug}.env"), vm
    )
    workspace = expand_remote(
        str(project.get("workspace") or f"~/workspace/{slug}"), vm
    )
    workspace_env = workspace + "/.omni-local/env"
    host = (vm.get("vm") or {}).get("network", {}).get("ipv4")
    if not host:
        raise SyncError("vm.network.ipv4 is not configured in VM config")
    content = env_content(values)
    ssh_keys = secrets.get("ssh_keys") or []
    if not isinstance(ssh_keys, list) or not all(isinstance(x, str) and x for x in ssh_keys):
        raise SyncError("secrets.ssh_keys must be a list of private-key paths")
    key_pairs: list[tuple[Path, Path]] = []
    for raw in ssh_keys:
        private = Path(raw).expanduser()
        public = Path(str(private) + ".pub")
        if not private.is_file():
            raise SyncError(f"SSH private key not found: {private}")
        if not public.is_file():
            raise SyncError(f"SSH public key not found: {public}")
        key_pairs.append((private, public))
    if dry_run:
        print(f"[dry-run] would write keys {', '.join(values)} to {secrets_file} and {workspace_env}")
        if key_pairs:
            print("[dry-run] would upload SSH key pairs: " + ", ".join(p.name for p, _ in key_pairs))
        return secrets_file, workspace_env
    script = (
        "set -eu\n"
        "umask 077\n"
        f"mkdir -p {shlex.quote(str(Path(secrets_file).parent))} {shlex.quote(str(Path(workspace_env).parent))}\n"
        f"cat > {shlex.quote(secrets_file)}\n"
        f"chmod 600 {shlex.quote(secrets_file)}\n"
    )
    if secrets_file != workspace_env:
        script += (
            f"cp {shlex.quote(secrets_file)} {shlex.quote(workspace_env)}\n"
            f"chmod 600 {shlex.quote(workspace_env)}\n"
        )
    cmd = ssh_command(vm, str(host)) + [script]
    proc = subprocess.run(cmd, input=content, capture_output=True, check=False)
    if proc.returncode != 0:
        raise SyncError(
            f"remote env write failed (exit {proc.returncode}): "
            + proc.stderr.decode(errors="replace").strip()[:500]
        )
    remote_ssh_dir = workspace + "/.omni-local/ssh"
    for private, public in key_pairs:
        for source, name, mode in (
            (private, private.name, "600"),
            (public, public.name, "644"),
        ):
            remote_file = remote_ssh_dir + "/" + name
            key_script = (
                "set -eu\n"
                "umask 077\n"
                f"mkdir -p {shlex.quote(remote_ssh_dir)}\n"
                f"chmod 700 {shlex.quote(remote_ssh_dir)}\n"
                f"cat > {shlex.quote(remote_file)}\n"
                f"chmod {mode} {shlex.quote(remote_file)}\n"
            )
            proc = subprocess.run(
                ssh_command(vm, str(host)) + [key_script],
                input=source.read_bytes(), capture_output=True, check=False,
            )
            if proc.returncode != 0:
                raise SyncError(
                    f"remote SSH key upload failed for {name} (exit {proc.returncode}): "
                    + proc.stderr.decode(errors="replace").strip()[:500]
                )
    print(f"[ok] wrote {len(values)} key(s) ({', '.join(values)}) to {secrets_file} and {workspace_env}")
    if key_pairs:
        print("[ok] uploaded SSH key pairs: " + ", ".join(p.name for p, _ in key_pairs))
    return secrets_file, workspace_env


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Push operator secrets into the project env files.")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("push")
    p.add_argument("--project-config", required=True)
    p.add_argument("--vm-config", default=str(Path.home() / ".config/omni/omni-vm.json"))
    p.add_argument("--source", choices=["process", "file", "auto"], default="auto")
    p.add_argument("--source-file")
    p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    try:
        project = load_json(Path(args.project_config).expanduser().resolve())
        vm = load_json(Path(args.vm_config).expanduser().resolve())
        values = collect_values(project, args.source, args.source_file)
        push(project, vm, values, args.dry_run)
    except SyncError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
