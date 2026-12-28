#!/usr/bin/env python3
"""Create and validate operator configs under ~/.config/omni/.

Commands:
    omni-config.py init-vm [--config PATH] [--force]
    omni-config.py init-project <slug> [--projects-dir PATH] [--force]
    omni-config.py validate [--config PATH] [--projects-dir PATH]

No secrets are written. Proxmox credentials are referenced by environment
variable names or a path to an operator-owned 0600 secret file.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
IPV4_RE = re.compile(
    r"^(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"
    r"(\.(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])){3}$"
)


def default_vm_config() -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "provider": "proxmox",
        "proxmox": {
            "endpoint": "https://pve-node-01.example.net:8006/",
            "endpoint_env": "PROXMOX_VE_ENDPOINT",
            "api_token_env": "PROXMOX_VE_API_TOKEN",
            "insecure": True,
            "node": "pve-node-01",
        },
        "vm": {
            "name": "omni-01",
            "vm_id": 200,
            "image": {
                "url": "https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2",
                "filename": "debian-13-genericcloud-amd64.qcow2",
                "checksum": None,
                "checksum_algorithm": None,
            },
            "storage": "local-lvm",
            "import_storage": "local",
            "cores": 4,
            "cpu_type": "x86-64-v2-AES",
            "memory_mb": 16384,
            "disk_gb": 100,
            "ostype": "l26",
            "bridge": "vmbr0",
            "network": {
                "ipv4": "192.0.2.10",
                "prefix": 24,
                "gateway": "192.0.2.1",
                "dns": ["192.0.2.1"],
            },
            "cloud_init": {
                "user": "debian",
                "ssh_public_key_path": "~/.ssh/id_ed25519.pub",
            },
            "agent": True,
            "onboot": True,
            "tags": ["omni", "base"],
        },
        "ssh": {
            "user": "debian",
            "port": 22,
            "use_agent": True,
            "public_key_path": "~/.ssh/id_ed25519.pub",
            "private_key_path": "~/.ssh/id_ed25519",
            "known_hosts_path": "~/.ssh/known_hosts.omni",
        },
        "bootstrap": {
            "enabled": True,
            "user": "debian",
            "docker": True,
            "providers_file": "",
            "workspace_root": "/home/debian/workspace",
            "extra_packages": [],
            "opencode": {
                "install_url": "https://opencode.ai/install",
                "version": None,
            },
            "tailscale": {
                "enabled": False,
                "install_url": "https://tailscale.com/install.sh",
            },
            "omni": {
                "source": "local",
                "path": "",
                "target_dir": "/home/debian/omni-agent-builder",
            },
        },
    }
    schema = HERE.parent / "config" / "omni-vm.schema.json"
    if schema.is_file():
        cfg = {"$schema": str(schema), **cfg}
    return cfg


def default_project_config(slug: str) -> dict[str, Any]:
    return {
        "project": slug,
        "name": slug.replace("-", " ").replace("_", " ").title(),
        "description": "Project description (no secrets).",
        "stack": {"backend": "rust", "frontend": "vue", "database": "postgres"},
        "repos": {
            "decision_logs": {
                "ssh_url": f"git@github.com:your-org/{slug}-decisions.git",
                "local_path": "decision_logs",
                "purpose": "strategy, requirements, ADRs, traceability, release notes",
            },
            "ui_design": {
                "ssh_url": f"git@github.com:your-org/{slug}-ui.git",
                "local_path": "ui_design",
                "purpose": "wireframes, design tokens, UX specs, exported prototypes",
            },
            "frontend": {
                "ssh_url": f"git@github.com:your-org/{slug}-frontend.git",
                "local_path": "frontend",
                "purpose": "frontend source code",
            },
            "backend": {
                "ssh_url": f"git@github.com:your-org/{slug}-backend.git",
                "local_path": "backend",
                "purpose": "backend source code",
            },
        },
        "tiers": {
            "t1": "opencode/deepseek-v4.1-flash",
            "t1_design": "opencode-go/minimax-m4",
            "t1_critic": "opencode-go/glm-5.4",
            "t2": "opencode/deepseek-v4.1-flash",
            "t3": "opencode/deepseek-v4.1-flash",
        },
        "secrets": {
            "env_file": f"~/.config/omni/secrets/{slug}.env",
            "source_file": f"~/.config/omni/secrets/{slug}.env",
            "required_env": ["OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY", "GITHUB_TOKEN"],
            "optional_env": ["XIAOMI_MIMO_API_KEY"],
            "ssh_keys": [],
        },
        "ports": {"range": "18100-18199", "prototype_http": 18100, "api": 18101},
        "local_env": {
            "runtime": "docker",
            "cwd": "backend",
            "services": [
                {
                    "name": "db",
                    "kind": "database",
                    "engine": "postgres",
                    "container": "postgres-container",
                    "host": "127.0.0.1",
                    "port": 5432,
                }
            ],
            "scripts": {
                "up": "bash scripts/dev-up.sh",
                "down": "bash scripts/dev-down.sh",
                "migrate": "bash scripts/db-migrate.sh",
            },
        },
    }


def load_omni_vm():
    spec = importlib.util.spec_from_file_location("omni_vm", HERE / "omni-vm.py")
    if spec is None or spec.loader is None:
        raise SystemExit("[x] cannot load omni-vm.py from " + str(HERE))
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("omni_vm", module)
    spec.loader.exec_module(module)
    return module


def _ask(prompt: str, default: str, cast: Callable[[str], Any] = str,
         validate: Callable[[Any], bool] | None = None) -> Any:
    while True:
        suffix = f" [{default}]" if default != "" else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        value = default if raw == "" else raw
        try:
            result = cast(value)
        except Exception:  # noqa: BLE001
            print("  invalid value; try again")
            continue
        if validate is not None and not validate(result):
            print("  invalid value; try again")
            continue
        return result


def _ask_bool(prompt: str, default: bool) -> bool:
    label = "yes" if default else "no"
    raw = input(f"{prompt} (yes/no) [{label}]: ").strip().lower()
    if raw == "":
        return default
    if raw in ("yes", "y", "true", "1"):
        return True
    if raw in ("no", "n", "false", "0"):
        return False
    print("  please answer yes or no")
    return _ask_bool(prompt, default)


def _ask_choice(prompt: str, default: str, choices: list[str]) -> str:
    raw = _ask(f"{prompt} ({'/'.join(choices)})", default)
    if raw not in choices:
        print(f"  choose one of: {', '.join(choices)}")
        return _ask_choice(prompt, default, choices)
    return raw


def _ask_list(prompt: str, default: list[str]) -> list[str]:
    raw = _ask(prompt + " (comma-separated)", ", ".join(default))
    return [item.strip() for item in raw.split(",") if item.strip()]


def interactive_vm_config(defaults: dict[str, Any]) -> dict[str, Any]:
    cfg = copy.deepcopy(defaults)
    px = cfg["proxmox"]
    vm = cfg["vm"]
    ssh = cfg.setdefault("ssh", {})
    boot = cfg.setdefault("bootstrap", {})

    print("\n== Proxmox connection ==")
    px["endpoint"] = _ask("API endpoint", str(px.get("endpoint", "")))
    px["endpoint_env"] = _ask("Endpoint env var name", str(px.get("endpoint_env", "PROXMOX_VE_ENDPOINT")))
    px["node"] = _ask("Proxmox node", str(px.get("node", "")))
    px["insecure"] = _ask_bool("Skip TLS verification (self-signed cert)", bool(px.get("insecure", True)))
    token_mode = _ask_choice("API token source", "env", ["env", "file"])
    if token_mode == "env":
        px["api_token_env"] = _ask(
            "Token env var name", str(px.get("api_token_env", "PROXMOX_VE_API_TOKEN"))
        )
        px.pop("token_id", None)
        px.pop("token_secret_file", None)
    else:
        px["token_id"] = _ask("Token ID (user@realm!tokenid)", str(px.get("token_id", "")))
        px["token_secret_file"] = _ask(
            "Token secret file path (0600 file containing only the secret)",
            str(px.get("token_secret_file", "")),
        )
        px.pop("api_token_env", None)

    print("\n== VM identity and resources ==")
    vm["name"] = _ask("VM name", str(vm.get("name", "omni-01")))
    vm["vm_id"] = _ask("VM ID", str(vm.get("vm_id", 200)), int,
                       lambda v: v > 0)
    image = vm.setdefault("image", {})
    image["url"] = _ask("Cloud image URL", str(image.get("url", "")))
    image["filename"] = _ask("Cloud image filename", str(image.get("filename", "")))
    vm["storage"] = _ask("VM disk storage", str(vm.get("storage", "local-lvm")))
    vm["import_storage"] = _ask("Image import storage", str(vm.get("import_storage", "local")))
    vm["cores"] = _ask("vCPU cores", str(vm.get("cores", 4)), int, lambda v: v > 0)
    vm["cpu_type"] = _ask("CPU type", str(vm.get("cpu_type", "x86-64-v2-AES")))
    vm["memory_mb"] = _ask("Memory MiB", str(vm.get("memory_mb", 16384)), int, lambda v: v > 0)
    vm["disk_gb"] = _ask("OS disk GiB", str(vm.get("disk_gb", 100)), int, lambda v: v > 0)
    vm["bridge"] = _ask("Network bridge", str(vm.get("bridge", "vmbr0")))

    print("\n== Network ==")
    net = vm.setdefault("network", {})
    net["ipv4"] = _ask("Static IPv4 address", str(net.get("ipv4", "")), str,
                       lambda v: bool(IPV4_RE.match(v)))
    net["prefix"] = _ask("IPv4 prefix", str(net.get("prefix", 24)), int,
                         lambda v: 8 <= v <= 30)
    net["gateway"] = _ask("IPv4 gateway", str(net.get("gateway", "")), str,
                          lambda v: bool(IPV4_RE.match(v)))
    net["dns"] = _ask_list("DNS servers", list(net.get("dns", ["192.0.2.1"])))

    print("\n== Cloud-init and SSH ==")
    ci = vm.setdefault("cloud_init", {})
    ci["user"] = _ask("Cloud-init/SSH user", str(ci.get("user", "debian")))
    ci["ssh_public_key_path"] = _ask(
        "SSH public key path (.pub)", str(ci.get("ssh_public_key_path", "~/.ssh/id_ed25519.pub"))
    )
    ssh["user"] = _ask("SSH user", str(ssh.get("user", ci["user"])))
    ssh["port"] = _ask("SSH port", str(ssh.get("port", 22)), int,
                       lambda v: 1 <= v <= 65535)
    ssh["use_agent"] = _ask_bool("Use ssh-agent for bootstrap", bool(ssh.get("use_agent", True)))
    ssh["public_key_path"] = _ask(
        "SSH public key path for agent selection", str(ssh.get("public_key_path", ci["ssh_public_key_path"]))
    )
    if not ssh["use_agent"]:
        ssh["private_key_path"] = _ask(
            "SSH private key path", str(ssh.get("private_key_path", "~/.ssh/id_ed25519"))
        )
    else:
        ssh["private_key_path"] = _ask(
            "SSH private key path (optional; unused with agent)", str(ssh.get("private_key_path", "~/.ssh/id_ed25519"))
        )
    ssh["known_hosts_path"] = _ask(
        "Known-hosts file for the VM", str(ssh.get("known_hosts_path", "~/.ssh/known_hosts.omni"))
    )

    print("\n== Bootstrap ==")
    boot["enabled"] = _ask_bool("Run post-boot bootstrap", bool(boot.get("enabled", True)))
    if boot["enabled"]:
        boot["user"] = _ask("Bootstrap user", str(boot.get("user", ci["user"])))
        boot["docker"] = _ask_bool("Install Docker", bool(boot.get("docker", True)))
        boot["workspace_root"] = _ask(
            "Workspace root on VM", str(boot.get("workspace_root", f"/home/{ci['user']}/workspace"))
        )
        boot["extra_packages"] = _ask_list(
            "Extra apt packages", list(boot.get("extra_packages", []))
        )
        boot["providers_file"] = _ask(
            "Operator providers config path (optional)",
            str(boot.get("providers_file", "")),
        )
        opencode = boot.setdefault("opencode", {})
        opencode["install_url"] = _ask(
            "OpenCode install URL", str(opencode.get("install_url", "https://opencode.ai/install"))
        )
        version = _ask("OpenCode version (optional)", str(opencode.get("version") or ""))
        opencode["version"] = version or None
        tailscale = boot.setdefault("tailscale", {})
        tailscale["enabled"] = _ask_bool(
            "Install Tailscale package (login remains owner action)",
            bool(tailscale.get("enabled", False)),
        )
        if tailscale["enabled"]:
            tailscale["install_url"] = _ask(
                "Tailscale install URL",
                str(tailscale.get("install_url", "https://tailscale.com/install.sh")),
            )
        omni = boot.setdefault("omni", {})
        omni["source"] = _ask_choice("Omni source", str(omni.get("source", "local")), ["local", "git"])
        if omni["source"] == "local":
            omni["path"] = _ask(
                "Local Omni checkout path (blank = current repo root)", str(omni.get("path", ""))
            )
            omni.pop("repo_url", None)
            omni.pop("ref", None)
        else:
            omni["repo_url"] = _ask("Omni git URL", str(omni.get("repo_url", "")))
            omni["ref"] = _ask("Omni git ref", str(omni.get("ref", "develop")))
            omni.pop("path", None)
        omni["target_dir"] = _ask(
            "Omni target directory on VM",
            str(omni.get("target_dir", f"/home/{ci['user']}/omni-agent-builder")),
        )
    return cfg


def validate_project_config(cfg: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(cfg, dict):
        return ["project config root must be an object"]
    project = cfg.get("project")
    if not isinstance(project, str) or not SLUG_RE.match(project):
        errors.append("project must be a valid lowercase slug")
    stack = cfg.get("stack")
    if not isinstance(stack, dict):
        errors.append("stack must be an object")
    else:
        for key in ("backend", "frontend", "database"):
            if not isinstance(stack.get(key), str) or not stack[key].strip():
                errors.append(f"stack.{key} is required")
    repos = cfg.get("repos")
    if not isinstance(repos, dict) or not repos:
        errors.append("repos must be a non-empty object")
    else:
        for name, repo in repos.items():
            if not isinstance(repo, dict):
                errors.append(f"repos.{name} must be an object")
                continue
            for key in ("ssh_url", "local_path", "purpose"):
                if not isinstance(repo.get(key), str) or not repo[key].strip():
                    errors.append(f"repos.{name}.{key} is required")
    tiers = cfg.get("tiers")
    if tiers is not None:
        if not isinstance(tiers, dict):
            errors.append("tiers must be an object")
        else:
            for key in ("t1", "t1_design", "t1_critic", "t2", "t3"):
                if tiers.get(key) is not None and not isinstance(tiers.get(key), str):
                    errors.append(f"tiers.{key} must be a string")
    return errors


def _write_json(path: Path, data: dict[str, Any], force: bool) -> None:
    if path.exists() and not force:
        raise SystemExit(f"[x] file exists: {path} (use --force to overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(data, indent=2) + "\n")
    os.chmod(path, 0o600)


def cmd_init_vm(args: argparse.Namespace, defaults: dict[str, Any] | None = None) -> int:
    path = Path(args.config).expanduser()
    if path.exists() and not args.force:
        print(f"[x] config already exists: {path} (use --force to overwrite)", file=sys.stderr)
        return 1
    base = defaults or default_vm_config()
    cfg = interactive_vm_config(base)
    omni_vm = load_omni_vm()
    errors = omni_vm.validate_config(cfg)
    if errors:
        print("[x] generated config is invalid:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    try:
        _write_json(path, cfg, force=args.force)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"[ok] wrote {path} (mode 600)")
    print("     edit if needed, then run: omni-vm validate --config " + str(path))
    return 0


def cmd_init_project(args: argparse.Namespace) -> int:
    slug = args.slug
    if not SLUG_RE.match(slug):
        print("[x] project slug must start with alphanumeric and use a-z, 0-9, ., _, -", file=sys.stderr)
        return 1
    projects_dir = Path(args.projects_dir).expanduser()
    path = projects_dir / f"{slug}.json"
    if path.exists() and not args.force:
        print(f"[x] project config already exists: {path} (use --force to overwrite)", file=sys.stderr)
        return 1
    cfg = default_project_config(slug)
    errors = validate_project_config(cfg)
    if errors:
        print("[x] generated project config is invalid:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    try:
        _write_json(path, cfg, force=args.force)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"[ok] wrote {path} (mode 600)")
    print("     edit repositories/stack/ports for this project; do not put secrets in it")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    errors: list[str] = []
    omni_vm = load_omni_vm()
    vm_path = Path(args.config).expanduser()
    if not vm_path.is_file():
        errors.append(f"VM config not found: {vm_path}")
    else:
        try:
            vm_cfg = json.loads(vm_path.read_text())
            errors.extend(f"{vm_path}: {e}" for e in omni_vm.validate_config(vm_cfg))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{vm_path}: invalid JSON: {exc}")
    projects_dir = Path(args.projects_dir).expanduser()
    project_files = sorted(projects_dir.glob("*.json")) if projects_dir.is_dir() else []
    for path in project_files:
        try:
            cfg = json.loads(path.read_text())
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path}: invalid JSON: {exc}")
            continue
        errors.extend(f"{path}: {e}" for e in validate_project_config(cfg))
    if errors:
        print("[x] operator config validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    print(f"[ok] VM config valid: {vm_path}")
    print(f"[ok] project configs valid: {len(project_files)} file(s) in {projects_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Create and validate Omni operator configs.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_vm = sub.add_parser("init-vm", help="interactively create ~/.config/omni/omni-vm.json")
    p_vm.add_argument("--config", default=str(Path.home() / ".config/omni/omni-vm.json"))
    p_vm.add_argument("--force", action="store_true")

    p_proj = sub.add_parser("init-project", help="create a generic project config")
    p_proj.add_argument("slug")
    p_proj.add_argument("--projects-dir", default=str(Path.home() / ".config/omni/projects"))
    p_proj.add_argument("--force", action="store_true")

    p_val = sub.add_parser("validate", help="validate operator VM + project configs")
    p_val.add_argument("--config", default=str(Path.home() / ".config/omni/omni-vm.json"))
    p_val.add_argument("--projects-dir", default=str(Path.home() / ".config/omni/projects"))
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init-vm":
        return cmd_init_vm(args)
    if args.command == "init-project":
        return cmd_init_project(args)
    return cmd_validate(args)


if __name__ == "__main__":
    sys.exit(main())
