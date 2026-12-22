#!/usr/bin/env python3
"""Project-agnostic Omni base-VM provisioning via the native Proxmox API.

The VM spec lives in a single JSON file (see config/omni-vm.example.json).
Projects are NOT part of this file: they are configured separately (see
config/projects/*.example.json) and run as containers/workspaces on the base
VM once it is ready.

Commands:
    omni-vm.py validate --config <file>   # local config/secrets-path checks
    omni-vm.py plan     --config <file>   # read-only Proxmox preflight
    omni-vm.py apply    --config <file>   # create + start + bootstrap VM
    omni-vm.py bootstrap --config <file>  # re-run only the post-boot bootstrap

Secrets are read from environment variables or an operator-owned secret file
referenced by the config; they are never printed or written to disk by this
tool.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import socket
import ssl
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
IPV4_RE = re.compile(
    r"^(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"
    r"(\.(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])){3}$"
)
PUBKEY_RE = re.compile(
    r"^(ssh-(ed25519|rsa)|ecdsa-sha2-|sk-ssh-ed25519@openssh.com|sk-ecdsa-sha2-)"
)
IMAGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]+\.(qcow2|img|raw|vma|tar)$")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
EXCLUDE_PARTS = {
    ".git", ".worktrees", ".omni-local", "__pycache__", ".pytest_cache",
    ".terraform", "node_modules", "target", "dist", ".astro", ".tmp",
    ".prval-tmp", "staging",
}


class OmniVmError(Exception):
    """Expected user-facing error."""


class ConfigError(OmniVmError):
    """Invalid configuration or missing local prerequisite."""


class ProxmoxError(OmniVmError):
    """Proxmox API or task failure."""


def expand_path(value: str) -> Path:
    return Path(value).expanduser()


def load_config(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(f"invalid config JSON {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("config root must be a JSON object")
    return data


def _require_mapping(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    value = cfg.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"config.{key} must be an object")
    return value


def _require_str(mapping: dict[str, Any], key: str, prefix: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{prefix}.{key} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigError(f"{label} must be a positive integer")
    return value


def _bool(value: Any, label: str, default: bool) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ConfigError(f"{label} must be true or false")
    return value


def validate_config(cfg: dict[str, Any]) -> list[str]:
    """Validate static config and local file prerequisites. No network calls."""
    errors: list[str] = []

    def add(fn):
        try:
            fn()
        except ConfigError as exc:
            errors.append(str(exc))

    provider = cfg.get("provider")
    if provider != "proxmox":
        errors.append("provider must be 'proxmox'")

    def check_proxmox() -> None:
        px = _require_mapping(cfg, "proxmox")
        _require_str(px, "node", "proxmox")
        endpoint = px.get("endpoint")
        endpoint_env = px.get("endpoint_env")
        if not endpoint and not endpoint_env:
            raise ConfigError("proxmox requires endpoint or endpoint_env")
        if endpoint and not re.match(r"^https?://", str(endpoint)):
            raise ConfigError("proxmox.endpoint must be an http(s) URL")
        if endpoint_env and not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", str(endpoint_env)):
            raise ConfigError("proxmox.endpoint_env must be an env variable name")
        token_env = px.get("api_token_env", "PROXMOX_VE_API_TOKEN")
        if token_env and not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", str(token_env)):
            raise ConfigError("proxmox.api_token_env must be an env variable name")
        if not token_env and not (px.get("token_id") and px.get("token_secret_file")):
            raise ConfigError("proxmox requires api_token_env or token_id + token_secret_file")
        if px.get("token_id") and not px.get("token_secret_file"):
            raise ConfigError("proxmox.token_id requires proxmox.token_secret_file")
        if px.get("token_secret_file") and not px.get("token_id"):
            raise ConfigError("proxmox.token_secret_file requires proxmox.token_id")
        if px.get("token_secret_file"):
            token_path = expand_path(str(px["token_secret_file"]))
            if not token_path.is_file():
                raise ConfigError(f"proxmox.token_secret_file not found: {token_path}")
        _bool(px.get("insecure"), "proxmox.insecure", True)

    def check_vm() -> None:
        vm = _require_mapping(cfg, "vm")
        name = _require_str(vm, "name", "vm")
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", name):
            raise ConfigError("vm.name contains invalid characters")
        _positive_int(vm.get("vm_id"), "vm.vm_id")
        image = _require_mapping(vm, "image")
        url = _require_str(image, "url", "vm.image")
        if not re.match(r"^https?://", url):
            raise ConfigError("vm.image.url must be an http(s) URL")
        filename = _require_str(image, "filename", "vm.image")
        if not IMAGE_NAME_RE.match(filename):
            raise ConfigError("vm.image.filename must be a plain image filename")
        _require_str(vm, "storage", "vm")
        _require_str(vm, "import_storage", "vm")
        _positive_int(vm.get("cores"), "vm.cores")
        _positive_int(vm.get("memory_mb"), "vm.memory_mb")
        _positive_int(vm.get("disk_gb"), "vm.disk_gb")
        _require_str(vm, "bridge", "vm")
        net = _require_mapping(vm, "network")
        ipv4 = _require_str(net, "ipv4", "vm.network")
        if not IPV4_RE.match(ipv4):
            raise ConfigError("vm.network.ipv4 must be a bare IPv4 address")
        prefix = net.get("prefix")
        if isinstance(prefix, bool) or not isinstance(prefix, int) or not 8 <= prefix <= 30:
            raise ConfigError("vm.network.prefix must be an integer between 8 and 30")
        gw = _require_str(net, "gateway", "vm.network")
        if not IPV4_RE.match(gw):
            raise ConfigError("vm.network.gateway must be a bare IPv4 address")
        dns = net.get("dns")
        if not isinstance(dns, list) or not dns or not all(isinstance(x, str) and x for x in dns):
            raise ConfigError("vm.network.dns must be a non-empty list of strings")
        ci = _require_mapping(vm, "cloud_init")
        user = _require_str(ci, "user", "vm.cloud_init")
        if not re.match(r"^[a-z_][a-z0-9_-]*$", user):
            raise ConfigError("vm.cloud_init.user must be a valid lowercase Linux username")
        pub_path = expand_path(_require_str(ci, "ssh_public_key_path", "vm.cloud_init"))
        if not pub_path.is_file():
            raise ConfigError(f"vm.cloud_init.ssh_public_key_path not found: {pub_path}")
        key = pub_path.read_text().strip()
        if not PUBKEY_RE.match(key) or "PRIVATE KEY" in key:
            raise ConfigError("vm.cloud_init.ssh_public_key_path must contain an OpenSSH public key")
        _bool(vm.get("agent"), "vm.agent", True)
        _bool(vm.get("onboot"), "vm.onboot", True)
        tags = vm.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) and t for t in tags):
            raise ConfigError("vm.tags must be a list of strings")

    def check_ssh() -> None:
        ssh = cfg.get("ssh", {})
        if not isinstance(ssh, dict):
            raise ConfigError("ssh must be an object")
        use_agent = _bool(ssh.get("use_agent"), "ssh.use_agent", True)
        vm = cfg.get("vm") if isinstance(cfg.get("vm"), dict) else {}
        ci = vm.get("cloud_init") if isinstance(vm.get("cloud_init"), dict) else {}
        pub = ssh.get("public_key_path") or ci.get("ssh_public_key_path")
        if pub:
            pub_path = expand_path(str(pub))
            if not pub_path.is_file():
                raise ConfigError(f"ssh.public_key_path not found: {pub_path}")
        if not use_agent:
            priv = ssh.get("private_key_path")
            if not priv:
                raise ConfigError("ssh.private_key_path is required when ssh.use_agent is false")
            if not expand_path(str(priv)).is_file():
                raise ConfigError(f"ssh.private_key_path not found: {expand_path(str(priv))}")
        port = ssh.get("port", 22)
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ConfigError("ssh.port must be an integer between 1 and 65535")

    def check_bootstrap() -> None:
        boot = cfg.get("bootstrap", {})
        if not isinstance(boot, dict):
            raise ConfigError("bootstrap must be an object")
        if not _bool(boot.get("enabled"), "bootstrap.enabled", True):
            return
        _require_str(boot, "workspace_root", "bootstrap")
        omni = _require_mapping(boot, "omni")
        source = omni.get("source", "local")
        if source not in ("local", "git"):
            raise ConfigError("bootstrap.omni.source must be 'local' or 'git'")
        _require_str(omni, "target_dir", "bootstrap.omni")
        if source == "local" and omni.get("path"):
            path = expand_path(str(omni["path"]))
            if not path.is_dir():
                raise ConfigError(f"bootstrap.omni.path not found: {path}")
        if source == "git":
            _require_str(omni, "repo_url", "bootstrap.omni")
        opencode = boot.get("opencode", {})
        if not isinstance(opencode, dict):
            raise ConfigError("bootstrap.opencode must be an object")
        if opencode.get("install_url") and not re.match(r"^https?://", str(opencode["install_url"])):
            raise ConfigError("bootstrap.opencode.install_url must be an http(s) URL")
        extra = boot.get("extra_packages", [])
        if not isinstance(extra, list) or not all(isinstance(p, str) and p for p in extra):
            raise ConfigError("bootstrap.extra_packages must be a list of strings")
        _bool(boot.get("docker"), "bootstrap.docker", True)
        tailscale = boot.get("tailscale", {})
        if not isinstance(tailscale, dict):
            raise ConfigError("bootstrap.tailscale must be an object")
        tailscale_enabled = _bool(tailscale.get("enabled"), "bootstrap.tailscale.enabled", False)
        if tailscale.get("install_url") and not re.match(r"^https?://", str(tailscale["install_url"])):
            raise ConfigError("bootstrap.tailscale.install_url must be an http(s) URL")
        _bool(tailscale.get("ssh"), "bootstrap.tailscale.ssh", True)
        ts_env = tailscale.get("auth_key_env")
        if ts_env:
            if not isinstance(ts_env, str) or not ENV_NAME_RE.match(ts_env):
                raise ConfigError("bootstrap.tailscale.auth_key_env must be an env variable name")
        ts_file = tailscale.get("auth_key_file")
        if ts_file:
            if not isinstance(ts_file, str):
                raise ConfigError("bootstrap.tailscale.auth_key_file must be a string")
            if not expand_path(ts_file).is_file():
                raise ConfigError(
                    f"bootstrap.tailscale.auth_key_file not found: {expand_path(ts_file)}"
                )
        if (ts_env or ts_file) and not tailscale_enabled:
            raise ConfigError(
                "bootstrap.tailscale.auth_key_env/auth_key_file requires bootstrap.tailscale.enabled=true"
            )
        providers_file = boot.get("providers_file")
        if providers_file:
            if not isinstance(providers_file, str):
                raise ConfigError("bootstrap.providers_file must be a string")
            if not expand_path(providers_file).is_file():
                raise ConfigError(f"bootstrap.providers_file not found: {expand_path(providers_file)}")

    for check in (check_proxmox, check_vm, check_ssh, check_bootstrap):
        add(check)
    return errors


def resolve_endpoint(cfg: dict[str, Any]) -> str:
    px = cfg["proxmox"]
    env_name = px.get("endpoint_env")
    if env_name and os.environ.get(env_name):
        return str(os.environ[env_name]).strip()
    endpoint = px.get("endpoint")
    if not endpoint:
        raise ConfigError(
            f"Proxmox endpoint missing: set {env_name or 'PROXMOX_VE_ENDPOINT'} or proxmox.endpoint"
        )
    return str(endpoint).strip()


def resolve_token(cfg: dict[str, Any]) -> str:
    px = cfg["proxmox"]
    env_name = px.get("api_token_env", "PROXMOX_VE_API_TOKEN")
    if env_name and os.environ.get(env_name):
        return os.environ[env_name].strip()
    token_id = px.get("token_id")
    token_file = px.get("token_secret_file")
    if token_id and token_file:
        path = expand_path(str(token_file))
        try:
            secret = path.read_text().strip()
        except FileNotFoundError as exc:
            raise ConfigError(f"proxmox token secret file not found: {path}") from exc
        if not secret:
            raise ConfigError(f"proxmox token secret file is empty: {path}")
        return f"{token_id}={secret}"
    raise ConfigError(
        f"Proxmox API token missing: set {env_name} or proxmox.token_id + proxmox.token_secret_file"
    )


def resolve_tailscale_auth_key(cfg: dict[str, Any]) -> str | None:
    """Return the Tailscale auth key for bootstrap, or None for owner-login mode.

    The value is read from the environment variable named by
    ``bootstrap.tailscale.auth_key_env`` or from the operator-owned file
    ``bootstrap.tailscale.auth_key_file``. It is never stored in the config.
    """
    boot = cfg.get("bootstrap", {}) or {}
    tailscale = boot.get("tailscale", {}) or {}
    if not tailscale.get("enabled"):
        return None
    env_name = str(tailscale.get("auth_key_env") or "")
    file_value = str(tailscale.get("auth_key_file") or "")
    if not env_name and not file_value:
        return None
    if env_name and os.environ.get(env_name):
        key = str(os.environ[env_name]).strip()
        if key:
            return key
    if file_value:
        path = expand_path(file_value)
        try:
            key = path.read_text().strip()
        except FileNotFoundError as exc:
            raise ConfigError(f"bootstrap.tailscale.auth_key_file not found: {path}") from exc
        if not key:
            raise ConfigError(f"bootstrap.tailscale.auth_key_file is empty: {path}")
        return key
    raise ConfigError(
        f"Tailscale auth key missing: set {env_name} or bootstrap.tailscale.auth_key_file"
    )


def public_key(cfg: dict[str, Any]) -> str:
    vm = cfg["vm"]
    path = expand_path(str(vm["cloud_init"]["ssh_public_key_path"]))
    return path.read_text().strip()


class ProxmoxClient:
    """Minimal native Proxmox VE API client (stdlib only)."""

    def __init__(self, endpoint: str, token: str, insecure: bool = True, timeout: int = 60):
        base = endpoint.rstrip("/")
        if not base.endswith("/api2/json"):
            base += "/api2/json"
        self.endpoint = base
        self.token = token
        self.timeout = timeout
        self.ssl_context = (
            ssl._create_unverified_context() if insecure else ssl.create_default_context()
        )

    def _request(self, method: str, path: str, data: dict[str, Any] | None = None,
                 params: dict[str, Any] | None = None) -> Any:
        url = self.endpoint + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "Authorization": "PVEAPIToken=" + self.token,
            "Accept": "application/json",
        }
        body = None
        if data is not None:
            body = urllib.parse.urlencode(
                {k: str(v) for k, v in data.items() if v is not None}
            ).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self.ssl_context) as resp:
                raw = resp.read().decode()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode(errors="replace")[:500]
            except Exception:  # noqa: BLE001
                pass
            raise ProxmoxError(
                f"Proxmox API {method} {path} failed: HTTP {exc.code} {detail}".strip()
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise ProxmoxError(f"Proxmox API {method} {path} failed: {type(exc).__name__}: {exc}") from exc
        if not raw.strip():
            return None
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProxmoxError(f"Proxmox API {method} {path} returned invalid JSON") from exc
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self._request("GET", path, params=params)

    def post(self, path: str, data: dict[str, Any] | None = None) -> Any:
        return self._request("POST", path, data=data or {})

    def put(self, path: str, data: dict[str, Any] | None = None) -> Any:
        return self._request("PUT", path, data=data or {})

    def wait_task(self, node: str, upid: Any, timeout: int = 3600) -> None:
        if not isinstance(upid, str) or not upid:
            return
        quoted = urllib.parse.quote(upid, safe="")
        deadline = time.monotonic() + timeout
        while True:
            status = self.get(f"/nodes/{urllib.parse.quote(node, safe='')}/tasks/{quoted}/status")
            if not isinstance(status, dict):
                raise ProxmoxError(f"unexpected Proxmox task status for {upid}")
            if status.get("status") == "stopped":
                if status.get("exitstatus") != "OK":
                    raise ProxmoxError(
                        f"Proxmox task {upid} failed: {status.get('exitstatus', 'unknown')}"
                    )
                return
            if time.monotonic() >= deadline:
                raise ProxmoxError(f"Proxmox task {upid} timed out")
            time.sleep(1)


def preflight(client: ProxmoxClient, cfg: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Read-only checks against Proxmox. Returns (info, errors)."""
    px = cfg["proxmox"]
    vm = cfg["vm"]
    node = str(px["node"])
    node_q = urllib.parse.quote(node, safe="")
    errors: list[str] = []
    info: dict[str, Any] = {
        "image_present": False,
        "vm_exists": False,
        "storages": {},
    }

    try:
        version = client.get("/version")
        info["version"] = version.get("version") if isinstance(version, dict) else None
    except ProxmoxError as exc:
        errors.append(f"Proxmox API check failed: {exc}")
        return info, errors

    try:
        nodes = client.get("/nodes")
        names = {
            n.get("node") for n in nodes if isinstance(n, dict)
        } if isinstance(nodes, list) else set()
        if node not in names:
            errors.append(f"Proxmox node not found: {node}")
    except ProxmoxError as exc:
        errors.append(f"could not list Proxmox nodes: {exc}")

    try:
        resources = client.get("/cluster/resources", params={"type": "vm"})
        if isinstance(resources, list):
            for item in resources:
                if isinstance(item, dict) and str(item.get("vmid")) == str(vm["vm_id"]):
                    info["vm_exists"] = True
                    info["existing_vm"] = {
                        "vmid": item.get("vmid"),
                        "name": item.get("name"),
                        "node": item.get("node"),
                    }
                    break
        if info["vm_exists"]:
            errors.append(f"VMID {vm['vm_id']} already exists")
    except ProxmoxError as exc:
        errors.append(f"could not check cluster VMIDs: {exc}")

    try:
        storages = client.get(f"/nodes/{node_q}/storage")
        if isinstance(storages, list):
            for item in storages:
                if isinstance(item, dict) and item.get("storage"):
                    info["storages"][str(item["storage"])] = item
        for label, key in (("storage", "storage"), ("import_storage", "import_storage")):
            sid = str(vm[key])
            st = info["storages"].get(sid)
            if not st:
                errors.append(f"{label} not found on {node}: {sid}")
                continue
            if not st.get("active", True):
                errors.append(f"{label} is not active on {node}: {sid}")
            content = str(st.get("content", ""))
            if key == "storage" and "images" not in content.split(","):
                errors.append(f"storage {sid} does not allow images content (content={content!r})")
            if key == "import_storage" and "import" not in content.split(","):
                errors.append(f"import_storage {sid} does not allow import content (content={content!r})")
    except ProxmoxError as exc:
        errors.append(f"could not check storages: {exc}")

    import_storage = str(vm["import_storage"])
    filename = str(vm["image"]["filename"])
    try:
        content = client.get(
            f"/nodes/{node_q}/storage/{urllib.parse.quote(import_storage, safe='')}/content",
            params={"content": "import"},
        )
        if isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                volid = str(item.get("volid", ""))
                name = str(item.get("filename", ""))
                if volid.endswith(f":import/{filename}") or name == filename:
                    info["image_present"] = True
                    info["image_volid"] = volid or f"{import_storage}:import/{filename}"
                    break
    except ProxmoxError as exc:
        errors.append(f"could not check import storage content: {exc}")

    return info, errors


def print_plan(cfg: dict[str, Any], info: dict[str, Any]) -> None:
    vm = cfg["vm"]
    px = cfg["proxmox"]
    net = vm["network"]
    print("Omni base VM plan (project-agnostic)")
    print(f"  provider: proxmox ({resolve_endpoint(cfg)})")
    print(f"  node:     {px['node']}")
    print(f"  vm:       {vm['name']} (VMID {vm['vm_id']})")
    print(
        f"  size:     {vm['cores']} vCPU / {vm['memory_mb']} MiB / "
        f"{vm['disk_gb']} GiB on {vm['storage']}"
    )
    print(
        f"  network:  {net['ipv4']}/{net['prefix']} gw {net['gateway']} "
        f"dns {','.join(net['dns'])} bridge {vm['bridge']}"
    )
    print(f"  image:    {vm['image']['url']}")
    image_state = "present" if info.get("image_present") else "will download"
    print(f"  image:    {vm['import_storage']}:import/{vm['image']['filename']} ({image_state})")
    boot = cfg.get("bootstrap", {})
    if boot.get("enabled", True):
        target = boot.get("omni", {}).get("target_dir", "")
        print(f"  bootstrap: install OpenCode + Omni into {target}")
        if boot.get("providers_file"):
            print(f"  providers: {boot['providers_file']}")
        tailscale = boot.get("tailscale", {}) or {}
        if tailscale.get("enabled"):
            if tailscale.get("auth_key_env") or tailscale.get("auth_key_file"):
                source = (
                    f"env {tailscale['auth_key_env']}"
                    if tailscale.get("auth_key_env")
                    else f"file {tailscale['auth_key_file']}"
                )
                ssh_note = " --ssh" if tailscale.get("ssh", True) else ""
                print(f"  tailscale: install + auto-join tailnet via auth key ({source}, tailscale up{ssh_note})")
            else:
                print("  tailscale: install package (owner login required before tailscale up --ssh)")
        else:
            print("  tailscale: not installed by bootstrap")
    else:
        print("  bootstrap: disabled")
    print("  writes:   none (plan only)")


def reset_known_host(cfg: dict[str, Any], host: str) -> None:
    """Remove a stale explicit host-key entry for a freshly created VM."""
    ssh_cfg = cfg.get("ssh", {})
    known_raw = ssh_cfg.get("known_hosts_path", "~/.ssh/known_hosts.omni")
    known = expand_path(str(known_raw))
    if not known.is_file():
        return
    try:
        subprocess.run(
            ["ssh-keygen", "-R", host, "-f", str(known)],
            capture_output=True, text=True, check=False, timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[i] could not remove stale known-host entry for {host}: {exc}")


def ssh_command(cfg: dict[str, Any], host: str) -> list[str]:
    vm_user = str(cfg["vm"]["cloud_init"]["user"])
    ssh_cfg = cfg.get("ssh", {})
    user = str(ssh_cfg.get("user") or vm_user)
    port = str(ssh_cfg.get("port", 22))
    known_hosts = expand_path(str(ssh_cfg.get("known_hosts_path", "~/.ssh/known_hosts.omni")))
    known_hosts.parent.mkdir(parents=True, exist_ok=True)
    opts = [
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", f"UserKnownHostsFile={known_hosts}",
        "-o", "LogLevel=ERROR",
    ]
    use_agent = ssh_cfg.get("use_agent", True)
    if use_agent:
        pub = ssh_cfg.get("public_key_path") or cfg["vm"]["cloud_init"]["ssh_public_key_path"]
        opts += ["-o", "IdentitiesOnly=yes", "-i", str(expand_path(str(pub)))]
    else:
        priv = ssh_cfg.get("private_key_path")
        if not priv:
            raise ConfigError("ssh.private_key_path is required when ssh.use_agent is false")
        opts += ["-o", "IdentitiesOnly=yes", "-i", str(expand_path(str(priv)))]
    return ["ssh", *opts, "-p", port, f"{user}@{host}"]


def ssh_run(cfg: dict[str, Any], host: str, command: str,
            input_bytes: bytes | None = None, timeout: int = 1800) -> subprocess.CompletedProcess:
    cmd = ssh_command(cfg, host) + [command]
    try:
        proc = subprocess.run(
            cmd,
            input=input_bytes,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise OmniVmError("ssh executable not found in PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise OmniVmError(f"SSH command timed out on {host}") from exc
    if proc.returncode != 0:
        out = proc.stdout.decode(errors="replace").strip()
        err = proc.stderr.decode(errors="replace").strip()
        combined = "\n".join(part for part in (out, err) if part)
        tail = "\n".join(combined.splitlines()[-15:])
        raise OmniVmError(
            f"SSH command failed on {host} (exit {proc.returncode}):\n{tail}"
        )
    return proc


def wait_for_ssh(cfg: dict[str, Any], host: str, timeout: int = 600) -> None:
    port = int(cfg.get("ssh", {}).get("port", 22))
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.create_connection((host, port), timeout=3):
                return
        except OSError:
            if time.monotonic() >= deadline:
                raise OmniVmError(f"timed out waiting for SSH on {host}:{port}")
            time.sleep(5)


def make_repo_tar(repo_path: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path in sorted(repo_path.rglob("*")):
            rel = path.relative_to(repo_path)
            if any(part in EXCLUDE_PARTS for part in rel.parts):
                continue
            if rel.parts and rel.parts[0] in EXCLUDE_PARTS:
                continue
            if path.is_symlink():
                continue
            if path.is_file():
                tar.add(path, arcname=str(rel), recursive=False)
    return buf.getvalue()


def bootstrap_vm(cfg: dict[str, Any], host: str, repo_root: Path | None = None) -> None:
    boot = cfg.get("bootstrap", {})
    if not boot.get("enabled", True):
        print("[i] bootstrap disabled by config")
        return
    user = str(boot.get("user") or cfg["vm"]["cloud_init"]["user"])
    workspace_root = str(boot["workspace_root"])
    omni = boot.get("omni", {})
    target_dir = str(omni["target_dir"])
    source = str(omni.get("source", "local"))
    opencode = boot.get("opencode", {}) or {}
    install_url = str(opencode.get("install_url") or "https://opencode.ai/install")
    version = str(opencode.get("version") or "")
    extra_packages = " ".join(str(p) for p in boot.get("extra_packages", []))
    docker = "true" if boot.get("docker", True) else "false"
    tailscale_cfg = boot.get("tailscale", {}) or {}
    install_tailscale = "true" if tailscale_cfg.get("enabled", False) else "false"
    tailscale_install_url = str(
        tailscale_cfg.get("install_url") or "https://tailscale.com/install.sh"
    )
    tailscale_auth_key = resolve_tailscale_auth_key(cfg)
    tailscale_ssh = (
        "true" if _bool(tailscale_cfg.get("ssh"), "bootstrap.tailscale.ssh", True) else "false"
    )
    providers_remote = ""
    providers_file = boot.get("providers_file")
    if providers_file:
        src = expand_path(str(providers_file))
        if not src.is_file():
            raise ConfigError(f"bootstrap.providers_file not found: {src}")
        remote_home = "/root" if user == "root" else f"/home/{user}"
        providers_remote = f"{remote_home}/.config/omni/providers.json"
        q_parent = shlex.quote(f"{remote_home}/.config/omni")
        q_file = shlex.quote(providers_remote)
        print(f"[i] uploading provider config to {providers_remote}")
        ssh_run(
            cfg, host,
            f"mkdir -p {q_parent} && cat > {q_file}",
            input_bytes=src.read_bytes(),
            timeout=120,
        )
        ssh_run(cfg, host, f"chmod 600 {q_file}")

    ts_key_remote = ""
    if tailscale_auth_key:
        remote_home = "/root" if user == "root" else f"/home/{user}"
        ts_key_remote = f"{remote_home}/.config/omni/tailscale-authkey"
        q_ts_parent = shlex.quote(f"{remote_home}/.config/omni")
        q_ts_file = shlex.quote(ts_key_remote)
        print(f"[i] uploading Tailscale auth key to {ts_key_remote} (mode 600, removed after use)")
        ssh_run(
            cfg, host,
            f"umask 077 && mkdir -p {q_ts_parent} && cat > {q_ts_file} && chmod 600 {q_ts_file}",
            input_bytes=(tailscale_auth_key + "\n").encode(),
            timeout=120,
        )

    script_path = HERE / "omni-vm-bootstrap.sh"
    if not script_path.is_file():
        script_path = REPO_ROOT / "scripts" / "omni-vm-bootstrap.sh"
    if not script_path.is_file():
        raise OmniVmError(f"bootstrap script not found: {script_path}")
    script = script_path.read_bytes()

    if source == "local":
        src = expand_path(str(omni.get("path"))) if omni.get("path") else (repo_root or REPO_ROOT)
        if not src.is_dir():
            raise ConfigError(f"bootstrap.omni local source not found: {src}")
        tar_bytes = make_repo_tar(src)
        print(f"[i] uploading Omni checkout ({len(tar_bytes)} bytes) to {target_dir}")
        q_target = shlex.quote(target_dir)
        ssh_run(
            cfg, host,
            f"mkdir -p {q_target} && tar -xzf - -C {q_target}",
            input_bytes=tar_bytes,
            timeout=600,
        )
        ssh_run(cfg, host, f"sudo -n chown -R {shlex.quote(user)}:{shlex.quote(user)} {q_target}")
    else:
        print("[i] bootstrap will clone Omni from git on the VM")

    args = [
        "--user", user,
        "--workspace-root", workspace_root,
        "--omni-dir", target_dir,
        "--omni-source", source,
        "--docker", docker,
        "--opencode-install-url", install_url,
        "--opencode-version", version,
        "--extra-packages", extra_packages,
        "--tailscale", install_tailscale,
        "--tailscale-install-url", tailscale_install_url,
    ]
    if providers_remote:
        args += ["--providers-file", providers_remote]
    if ts_key_remote:
        args += ["--tailscale-auth-key-file", ts_key_remote]
        args += ["--tailscale-ssh", tailscale_ssh]
    if source == "git":
        args += ["--omni-repo-url", str(omni["repo_url"])]
        args += ["--omni-ref", str(omni.get("ref", "develop"))]
    remote = "sudo -n bash -s -- " + " ".join(shlex.quote(a) for a in args)
    print("[i] running base VM bootstrap (OpenCode + Omni)")
    try:
        proc = ssh_run(cfg, host, remote, input_bytes=script, timeout=3600)
    finally:
        if ts_key_remote:
            try:
                ssh_run(cfg, host, f"rm -f {shlex.quote(ts_key_remote)}", timeout=60)
            except OmniVmError as exc:
                print(f"[!] could not remove remote Tailscale auth key file: {exc}")
    out = proc.stdout.decode(errors="replace").strip()
    if out:
        print(out)
    print("[ok] VM bootstrap complete")


def wait_task_safe(client: ProxmoxClient, node: str, result: Any, timeout: int = 3600) -> None:
    if isinstance(result, str) and result.startswith("UPID:"):
        client.wait_task(node, result, timeout=timeout)
    elif isinstance(result, dict):
        upid = result.get("upid") or result.get("pid")
        if isinstance(upid, str) and upid.startswith("UPID:"):
            client.wait_task(node, upid, timeout=timeout)


def apply_vm(client: ProxmoxClient, cfg: dict[str, Any], host: str,
             skip_bootstrap: bool = False, repo_root: Path | None = None) -> None:
    px = cfg["proxmox"]
    vm = cfg["vm"]
    node = str(px["node"])
    node_q = urllib.parse.quote(node, safe="")
    image = vm["image"]
    filename = str(image["filename"])
    import_storage = str(vm["import_storage"])
    storage = str(vm["storage"])

    # 1. Cloud image (download only if not already present)
    content = client.get(
        f"/nodes/{node_q}/storage/{urllib.parse.quote(import_storage, safe='')}/content",
        params={"content": "import"},
    )
    present = False
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            if str(item.get("volid", "")).endswith(f":import/{filename}") or item.get("filename") == filename:
                present = True
                break
    if present:
        print(f"[ok] cloud image present: {import_storage}:import/{filename}")
    else:
        print(f"[i] downloading cloud image to {import_storage}:import/{filename}")
        payload: dict[str, Any] = {
            "content": "import",
            "filename": filename,
            "url": image["url"],
        }
        if image.get("checksum"):
            payload["checksum"] = image["checksum"]
            payload["checksum-algorithm"] = image.get("checksum_algorithm") or "sha512"
        result = client.post(
            f"/nodes/{node_q}/storage/{urllib.parse.quote(import_storage, safe='')}/download-url",
            data=payload,
        )
        wait_task_safe(client, node, result, timeout=3600)
        print("[ok] cloud image downloaded")

    # 2. Create VM (stopped) importing the cloud image
    pub = public_key(cfg)
    sshkeys = urllib.parse.quote(pub, safe="")
    net = vm["network"]
    create: dict[str, Any] = {
        "vmid": vm["vm_id"],
        "name": vm["name"],
        "memory": vm["memory_mb"],
        "cores": vm["cores"],
        "sockets": 1,
        "cpu": vm.get("cpu_type", "x86-64-v2-AES"),
        "scsihw": "virtio-scsi-single",
        "scsi0": (
            f"{storage}:0,import-from={import_storage}:import/{filename},"
            "aio=io_uring,discard=on,iothread=1"
        ),
        "ide2": f"{storage}:cloudinit",
        "net0": f"virtio,bridge={vm['bridge']},firewall=0",
        "ostype": vm.get("ostype", "l26"),
        "boot": "order=scsi0",
        "agent": "enabled=1,type=virtio",
        "onboot": "1" if vm.get("onboot", True) else "0",
        "ciuser": vm["cloud_init"]["user"],
        "sshkeys": sshkeys,
        "ipconfig0": f"ip={net['ipv4']}/{net['prefix']},gw={net['gateway']}",
        "nameserver": ",".join(net["dns"]),
        "tags": ";".join(vm.get("tags", [])),
        "description": "Omni base VM (project-agnostic). Managed by omni-vm.py.",
        "start": 0,
    }
    print(f"[i] creating VM {vm['name']} (VMID {vm['vm_id']}) on {node}")
    result = client.post(f"/nodes/{node_q}/qemu", data=create)
    wait_task_safe(client, node, result, timeout=1800)
    print("[ok] VM created")

    # 3. Resize OS disk to requested size
    print(f"[i] resizing scsi0 to {vm['disk_gb']}G")
    result = client.put(
        f"/nodes/{node_q}/qemu/{vm['vm_id']}/resize",
        data={"disk": "scsi0", "size": f"{vm['disk_gb']}G"},
    )
    wait_task_safe(client, node, result, timeout=1800)
    print("[ok] disk size set")

    # 4. Start
    print("[i] starting VM")
    result = client.post(f"/nodes/{node_q}/qemu/{vm['vm_id']}/status/start")
    wait_task_safe(client, node, result, timeout=1800)
    print("[ok] VM started")

    if skip_bootstrap:
        print("[i] bootstrap skipped (--no-bootstrap)")
        return
    reset_known_host(cfg, host)
    print(f"[i] waiting for SSH on {host}")
    wait_for_ssh(cfg, host, timeout=600)
    bootstrap_vm(cfg, host, repo_root=repo_root)


def cmd_validate(cfg: dict[str, Any]) -> int:
    errors = validate_config(cfg)
    if not errors:
        try:
            resolve_endpoint(cfg)
            resolve_token(cfg)
            resolve_tailscale_auth_key(cfg)
        except ConfigError as exc:
            errors.append(str(exc))
    if errors:
        print("[x] configuration validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    vm = cfg["vm"]
    print(f"[ok] config static checks passed: {vm['name']} (VMID {vm['vm_id']})")
    return 0


def make_client(cfg: dict[str, Any]) -> ProxmoxClient:
    px = cfg["proxmox"]
    return ProxmoxClient(
        endpoint=resolve_endpoint(cfg),
        token=resolve_token(cfg),
        insecure=bool(px.get("insecure", True)),
        timeout=int(px.get("timeout", 60)),
    )


def cmd_plan(cfg: dict[str, Any], client: ProxmoxClient | None = None) -> int:
    errors = validate_config(cfg)
    if errors:
        print("[x] configuration validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    try:
        client = client or make_client(cfg)
        resolve_tailscale_auth_key(cfg)
    except ConfigError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    try:
        info, pre_errors = preflight(client, cfg)
    except ProxmoxError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if pre_errors:
        print("[x] Proxmox preflight failed:", file=sys.stderr)
        for err in pre_errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    print_plan(cfg, info)
    print("[ok] preflight passed; no changes made")
    return 0


def cmd_apply(cfg: dict[str, Any], yes: bool, skip_bootstrap: bool,
              client: ProxmoxClient | None = None) -> int:
    errors = validate_config(cfg)
    if errors:
        print("[x] configuration validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    try:
        client = client or make_client(cfg)
        resolve_tailscale_auth_key(cfg)
    except ConfigError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    try:
        info, pre_errors = preflight(client, cfg)
    except ProxmoxError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if pre_errors:
        print("[x] Proxmox preflight failed:", file=sys.stderr)
        for err in pre_errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    print_plan(cfg, info)
    if not yes:
        try:
            answer = input("Type 'yes' to create/start/bootstrap this VM: ").strip()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("[i] aborted; nothing changed")
            return 1
    vm = cfg["vm"]
    host = str(vm["network"]["ipv4"])
    try:
        apply_vm(client, cfg, host, skip_bootstrap=skip_bootstrap)
    except OmniVmError as exc:
        print(f"[x] apply failed: {exc}", file=sys.stderr)
        return 1
    net = vm["network"]
    user = vm["cloud_init"]["user"]
    print(f"[ok] VM ready: {vm['name']} (VMID {vm['vm_id']})")
    print(f"     ssh: ssh {user}@{net['ipv4']}")
    print("     next: configure projects separately (see config/projects/*.example.json)")
    return 0


def cmd_bootstrap(cfg: dict[str, Any], reset_host_key: bool = False) -> int:
    errors = validate_config(cfg)
    if errors:
        print("[x] configuration validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    host = str(cfg["vm"]["network"]["ipv4"])
    try:
        resolve_tailscale_auth_key(cfg)
        if reset_host_key:
            reset_known_host(cfg, host)
        print(f"[i] waiting for SSH on {host}")
        wait_for_ssh(cfg, host, timeout=600)
        bootstrap_vm(cfg, host)
    except OmniVmError as exc:
        print(f"[x] bootstrap failed: {exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Provision a project-agnostic Omni base VM on Proxmox.")
    ap.add_argument("command", choices=["validate", "plan", "apply", "bootstrap"])
    ap.add_argument("--config", required=True, help="path to omni-vm JSON config")
    ap.add_argument("--yes", action="store_true", help="confirm apply without prompting")
    ap.add_argument("--no-bootstrap", action="store_true", help="skip post-boot OpenCode/Omni bootstrap")
    ap.add_argument("--reset-host-key", action="store_true", help="with bootstrap: remove stale known-host entry for the VM IP")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(Path(args.config).expanduser().resolve())
    except ConfigError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        return cmd_validate(cfg)
    if args.command == "plan":
        return cmd_plan(cfg)
    if args.command == "bootstrap":
        return cmd_bootstrap(cfg, reset_host_key=args.reset_host_key)
    return cmd_apply(cfg, yes=args.yes, skip_bootstrap=args.no_bootstrap)


if __name__ == "__main__":
    sys.exit(main())
