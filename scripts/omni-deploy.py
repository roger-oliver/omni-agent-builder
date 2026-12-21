#!/usr/bin/env python3
"""End-to-end Omni deployment: VM + provider/secrets sync + project workspace.

This is the operator-side orchestration wrapper around:
  omni-vm.py apply        (create/start/bootstrap the project-agnostic VM)
  omni-sync-env.py push   (upload project env keys + SSH key pairs)
  omni-project.py apply   (copy project config, clone repos, create container)

Usage:
    omni-deploy.py --vm-config ~/.config/omni/omni-vm.json \
      --project-config ~/.config/omni/projects/locateflow.json [--yes] [--skip-vm]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    if spec is None or spec.loader is None:
        raise SystemExit(f"[x] cannot load {filename}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(cmd: list[str], input_bytes: bytes | None = None, label: str = "") -> None:
    if label:
        print(f"[i] {label}")
    proc = subprocess.run(cmd, input=input_bytes)
    if proc.returncode != 0:
        raise SystemExit(f"[x] step failed ({proc.returncode}): {' '.join(cmd[:4])}")


def copy_project_config(vm_cfg: dict[str, Any], vm_mod, project_path: Path, slug: str) -> str:
    ssh_cfg = vm_cfg.get("ssh") or {}
    vm_ci = (vm_cfg.get("vm") or {}).get("cloud_init", {})
    user = str(ssh_cfg.get("user") or vm_ci.get("user") or "debian")
    home = "/root" if user == "root" else f"/home/{user}"
    remote_dir = f"{home}/.config/omni/projects"
    remote_path = f"{remote_dir}/{slug}.json"
    host = str((vm_cfg.get("vm") or {}).get("network", {}).get("ipv4", ""))
    if not host:
        raise SystemExit("[x] vm.network.ipv4 missing in VM config")
    cmd = vm_mod.ssh_command(vm_cfg, host)
    script = (
        f"mkdir -p {shlex.quote(remote_dir)} && "
        f"cat > {shlex.quote(remote_path)} && "
        f"chmod 600 {shlex.quote(remote_path)}"
    )
    run(cmd + [script], input_bytes=project_path.read_bytes(), label=f"uploading project config -> {remote_path}")
    return remote_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Deploy Omni VM, secrets, and project workspace end-to-end.")
    ap.add_argument("--vm-config", default=str(Path.home() / ".config/omni/omni-vm.json"))
    ap.add_argument("--project-config", action="append", default=[],
                    help="project JSON config (repeatable); default: ~/.config/omni/projects/*.json")
    ap.add_argument("--yes", action="store_true", help="confirm apply without prompting")
    ap.add_argument("--skip-vm", action="store_true", help="reuse an existing VM; skip VM apply")
    args = ap.parse_args(argv)

    vm_config = Path(args.vm_config).expanduser().resolve()
    project_configs = [Path(p).expanduser().resolve() for p in args.project_config]
    if not project_configs:
        projects_dir = Path.home() / ".config/omni/projects"
        project_configs = sorted(projects_dir.glob("*.json"))
    if not vm_config.is_file():
        print(f"[x] VM config not found: {vm_config}", file=sys.stderr)
        return 1
    if not project_configs:
        print("[x] no project configs found; use --project-config PATH", file=sys.stderr)
        return 1
    if not args.yes:
        try:
            answer = input(
                f"Type 'yes' to deploy VM {vm_config} and projects {[p.name for p in project_configs]}: "
            ).strip()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("[i] aborted; nothing changed")
            return 1

    vm_cfg = json.loads(vm_config.read_text())
    vm_mod = load_module("omni_vm_deploy", "omni-vm.py")

    if not args.skip_vm:
        run(
            [sys.executable, str(HERE / "omni-vm.py"), "apply",
             "--config", str(vm_config), "--yes"],
            label="step 1/3: creating and bootstrapping the base VM",
        )

    for project_path in project_configs:
        project = json.loads(project_path.read_text())
        slug = str(project.get("project") or "")
        if not slug:
            print(f"[x] project slug missing in {project_path}", file=sys.stderr)
            return 1
        run(
            [sys.executable, str(HERE / "omni-sync-env.py"), "push",
             "--project-config", str(project_path),
             "--vm-config", str(vm_config)],
            label=f"step 2/3: syncing secrets and SSH keys for {slug}",
        )
        remote_path = copy_project_config(vm_cfg, vm_mod, project_path, slug)
        host = str((vm_cfg.get("vm") or {}).get("network", {}).get("ipv4", ""))
        ssh_cmd = vm_mod.ssh_command(vm_cfg, host)
        remote_cmd = (
            f"omni-project apply --config {shlex.quote(remote_path)} --yes"
        )
        run(ssh_cmd + [remote_cmd], label=f"step 3/3: provisioning workspace/container for {slug}")

    print("[ok] end-to-end deployment complete")
    for project_path in project_configs:
        project = json.loads(project_path.read_text())
        workspace = project.get("workspace") or f"~/workspace/{project['project']}"
        print(f"     {project['project']}: {workspace}")
    print("     open the project on the VM and run: opencode")
    return 0


if __name__ == "__main__":
    sys.exit(main())
