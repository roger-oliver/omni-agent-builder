#!/usr/bin/env python3
"""Provision a project workspace on the Omni base VM from a project JSON config.

Commands:
    omni-project.py validate --config <project.json>
    omni-project.py plan     --config <project.json>
    omni-project.py apply    --config <project.json> [--yes] [--no-container]

The script is meant to run on the base VM as the project user. It:
  * creates the project workspace and clones/verifies the configured repositories;
  * writes .omni/project.json, .omni/orchestrator.config.json, .omni/tiers.json,
    a copied registry schema, and a project-local opencode.json using the
    permissive VM sandbox permission profile;
  * optionally starts a persistent Docker container for the project.

No secrets are generated or printed. Existing SSH keys under .omni-local/ssh or
an existing SSH agent are used for Git; HTTPS repos may use GITHUB_TOKEN from
.omni-local/env through a temporary askpass helper.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")

DEFAULT_PERMISSIONS = {
    "permissions": [
        {"action": "*", "resource": "*", "effect": "allow"},
        {"action": "shell", "resource": "git merge*main*", "effect": "ask"},
        {"action": "shell", "resource": "git merge*prod*", "effect": "ask"},
        {"action": "shell", "resource": "git merge*release*", "effect": "ask"},
        {"action": "shell", "resource": "git push*main*", "effect": "ask"},
        {"action": "shell", "resource": "git push*prod*", "effect": "ask"},
        {"action": "shell", "resource": "git push*release*", "effect": "ask"},
        {"action": "shell", "resource": "gh pr merge*", "effect": "ask"},
        {"action": "shell", "resource": "gh release*", "effect": "ask"},
        {"action": "shell", "resource": "kubectl apply*", "effect": "ask"},
        {"action": "shell", "resource": "kubectl delete*", "effect": "ask"},
        {"action": "shell", "resource": "argocd*", "effect": "ask"},
        {"action": "shell", "resource": "rm -rf*", "effect": "deny"},
        {"action": "shell", "resource": "git push --force*", "effect": "deny"},
        {"action": "shell", "resource": "gh repo create*", "effect": "deny"},
        {"action": "shell", "resource": "sudo*", "effect": "deny"},
    ],
    "compaction": {
        "auto": True,
        "background": True,
        "keep": {"tokens": 15000},
        "buffer": "1%",
    },
    "warming": {
        "prompt": "Do not perform any work. Reply with exactly: OK",
        "interval": "auto",
        "duration": "30 minutes",
    },
}

class ProjectError(Exception):
    """Expected user-facing error."""


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError as exc:
        raise ProjectError(f"config not found: {path}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ProjectError(f"invalid JSON {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectError(f"config root must be an object: {path}")
    return data


def validate_project(cfg: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    slug = cfg.get("project")
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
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
    if cfg.get("workspace") is not None and not isinstance(cfg.get("workspace"), str):
        errors.append("workspace must be a string")
    container = cfg.get("container")
    if container is not None and not isinstance(container, dict):
        errors.append("container must be an object")
    secrets = cfg.get("secrets")
    if secrets is not None:
        if not isinstance(secrets, dict):
            errors.append("secrets must be an object")
        else:
            if secrets.get("env_file") is not None and not isinstance(secrets.get("env_file"), str):
                errors.append("secrets.env_file must be a string")
            if secrets.get("source_file") is not None and not isinstance(secrets.get("source_file"), str):
                errors.append("secrets.source_file must be a string")
            for key in ("required_env", "optional_env", "ssh_keys"):
                value = secrets.get(key)
                if value is not None and (
                    not isinstance(value, list) or not all(isinstance(x, str) and x for x in value)
                ):
                    errors.append(f"secrets.{key} must be a list of strings")
    return errors


def workspace_path(cfg: dict[str, Any]) -> Path:
    raw = cfg.get("workspace") or f"~/workspace/{cfg['project']}"
    return Path(str(raw)).expanduser().resolve()


def permissions_template() -> dict[str, Any]:
    for path in (
        Path.home() / ".config/opencode/opencode-sandbox-permissions.json",
        REPO_ROOT / "config" / "opencode-sandbox-permissions.json",
        HERE / "opencode-sandbox-permissions.json",
    ):
        if path.is_file():
            return json.loads(path.read_text())
    return DEFAULT_PERMISSIONS


def parse_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def sync_env_file(workspace: Path, cfg: dict[str, Any], source_override: str | None = None) -> None:
    """Copy secrets.env_file onto <workspace>/.omni-local/env (mode 600)."""
    secrets = cfg.get("secrets") or {}
    required = secrets.get("required_env") or [
        "OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY", "GITHUB_TOKEN",
    ]
    optional = secrets.get("optional_env") or ["XIAOMI_MIMO_API_KEY"]
    dest = workspace / ".omni-local" / "env"
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(dest.parent, 0o700)
    source_raw = source_override or secrets.get("env_file")
    if source_raw:
        source = Path(str(source_raw)).expanduser()
        if not source.is_file():
            raise ProjectError(
                f"secrets.env_file not found: {source}; run omni-sync-env.py push "
                "--project-config ... --vm-config ..."
            )
        data = parse_env_file(source)
        missing = [k for k in required if not data.get(k)]
        if missing:
            raise ProjectError(
                "secrets.env_file missing required keys: " + ", ".join(missing)
            )
        if source.resolve() != dest.resolve():
            dest.write_bytes(source.read_bytes())
        os.chmod(dest, 0o600)
        present = [k for k in required + optional if data.get(k)]
        print("[ok] secrets synced to .omni-local/env: " + ", ".join(present))
        return
    if dest.is_file() and dest.stat().st_size > 0:
        data = parse_env_file(dest)
        missing = [k for k in required if not data.get(k)]
        if missing:
            raise ProjectError(
                ".omni-local/env is missing required keys: " + ", ".join(missing)
            )
        print("[i] secrets env already present; no secrets.env_file configured")
        return
    if secrets:
        raise ProjectError("secrets block is present but secrets.env_file is not configured")
    dest.touch(exist_ok=True)
    os.chmod(dest, 0o600)
    print("[i] no secrets block configured; .omni-local/env left empty")


def ssh_key(secrets_dir: Path) -> Path | None:
    ssh_dir = secrets_dir / "ssh"
    if not ssh_dir.is_dir():
        return None
    for path in sorted(ssh_dir.iterdir()):
        if path.is_file() and not path.name.endswith(".pub") and Path(str(path) + ".pub").is_file():
            return path
    return None


def github_https_url(url: str) -> str | None:
    if url.startswith("git@github.com:"):
        return "https://github.com/" + url[len("git@github.com:"):]
    if url.startswith("ssh://git@github.com/"):
        return "https://github.com/" + url[len("ssh://git@github.com/"):]
    return None


def ssh_key_usable(path: Path) -> bool:
    try:
        proc = subprocess.run(
            ["ssh-keygen", "-y", "-P", "", "-f", str(path)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        return proc.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def clone_repo(repo: dict[str, Any], dest: Path, secrets_dir: Path, env: dict[str, str]) -> None:
    url = str(repo["ssh_url"])
    branch = repo.get("branch")
    https_url = github_https_url(url)
    if dest.exists():
        if not (dest / ".git").is_dir():
            raise ProjectError(f"{dest} exists but is not a git repository")
        proc = subprocess.run(
            ["git", "-C", str(dest), "remote", "get-url", "origin"],
            capture_output=True, text=True, check=False,
        )
        remote = proc.stdout.strip()
        if remote not in {url, https_url}:
            raise ProjectError(f"{dest} origin mismatch: {remote} != {url}")
        if isinstance(branch, str) and branch:
            current = subprocess.run(
                ["git", "-C", str(dest), "branch", "--show-current"],
                capture_output=True, text=True, check=False,
            ).stdout.strip()
            if current != branch:
                dirty = subprocess.run(
                    ["git", "-C", str(dest), "status", "--porcelain"],
                    capture_output=True, text=True, check=False,
                ).stdout.strip()
                if dirty:
                    raise ProjectError(
                        f"{dest} is on branch {current or 'detached'}, expected {branch}, "
                        "and has uncommitted changes"
                    )
                fetch = subprocess.run(
                    ["git", "-C", str(dest), "fetch", "origin", branch],
                    capture_output=True, text=True, check=False,
                )
                if fetch.returncode != 0:
                    raise ProjectError(f"git fetch failed for {dest}: {fetch.stderr.strip()[:500]}")
                checkout = subprocess.run(
                    ["git", "-C", str(dest), "checkout", branch],
                    capture_output=True, text=True, check=False,
                )
                if checkout.returncode != 0:
                    raise ProjectError(f"git checkout failed for {dest}: {checkout.stderr.strip()[:500]}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)

    def run_clone(clone_url: str, token: str | None = None) -> subprocess.CompletedProcess:
        clone_env = os.environ.copy()
        key = ssh_key(secrets_dir)
        if clone_url.startswith("git@") or clone_url.startswith("ssh://"):
            if key:
                known = Path.home() / ".ssh" / "known_hosts"
                clone_env["GIT_SSH_COMMAND"] = (
                    f"ssh -i {shlex.quote(str(key))} -o IdentitiesOnly=yes "
                    "-o BatchMode=yes -o StrictHostKeyChecking=accept-new "
                    f"-o UserKnownHostsFile={shlex.quote(str(known))}"
                )
        with tempfile.TemporaryDirectory(prefix="omni-clone-") as td:
            if token:
                ask = Path(td) / "askpass.sh"
                ask.write_text(
                    "#!/bin/sh\n"
                    "case \"$1\" in\n"
                    "  *Username*) echo x-access-token ;;\n"
                    "  *Password*) echo \"$GITHUB_TOKEN\" ;;\n"
                    "  *) echo \"\" ;;\n"
                    "esac\n"
                )
                os.chmod(ask, 0o700)
                clone_env["GIT_ASKPASS"] = str(ask)
                clone_env["GIT_TERMINAL_PROMPT"] = "0"
                clone_env["GITHUB_TOKEN"] = token
            cmd = ["git", "clone"]
            if isinstance(branch, str) and branch:
                cmd += ["--branch", branch]
            cmd += [clone_url, str(dest)]
            return subprocess.run(
                cmd, env=clone_env, capture_output=True, text=True, check=False,
            )

    token = env.get("GITHUB_TOKEN")
    key = ssh_key(secrets_dir)
    key_ok = bool(key and ssh_key_usable(key))
    if https_url and token and not key_ok:
        proc = run_clone(https_url, token)
        if proc.returncode == 0:
            subprocess.run(
                ["git", "-C", str(dest), "remote", "set-url", "origin", url],
                capture_output=True, text=True, check=False,
            )
            return
        raise ProjectError(f"git clone failed for {dest}: {proc.stderr.strip()[:500]}")

    proc = run_clone(url)
    if proc.returncode == 0:
        return
    if https_url and token:
        proc2 = run_clone(https_url, token)
        if proc2.returncode == 0:
            subprocess.run(
                ["git", "-C", str(dest), "remote", "set-url", "origin", url],
                capture_output=True, text=True, check=False,
            )
            return
        proc = proc2
    raise ProjectError(
        f"git clone failed for {dest}: {proc.stderr.strip()[:500]}\n"
        "Hint: place an existing SSH key pair in .omni-local/ssh/ or use a"
        " reachable SSH agent; HTTPS requires GITHUB_TOKEN in .omni-local/env."
    )


def strip_agent_permissions(directory: Path) -> None:
    """Remove per-agent V1 permission blocks so sandbox global/project rules win."""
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
        out: list[str] = []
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


def write_project_files(workspace: Path, cfg: dict[str, Any], project_cfg_path: Path) -> None:
    slug = cfg["project"]
    omni_dir = workspace / ".omni"
    secrets_dir = workspace / ".omni-local"
    for path, mode in (
        (workspace, 0o755),
        (omni_dir, 0o755),
        (secrets_dir, 0o700),
        (secrets_dir / "ssh", 0o700),
        (workspace / ".worktrees", 0o755),
    ):
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, mode)

    (omni_dir / "project.json").write_text(json.dumps(cfg, indent=2) + "\n")
    (omni_dir / "tiers.json").write_text(
        json.dumps(cfg.get("tiers") or {
            "t1": "opencode/deepseek-v4.1-flash",
            "t1_design": "opencode-go/minimax-m4",
            "t1_critic": "opencode-go/glm-5.4",
            "t2": "opencode/deepseek-v4.1-flash",
            "t3": "opencode/deepseek-v4.1-flash",
        }, indent=2) + "\n"
    )

    repos = {}
    for role, repo in cfg["repos"].items():
        repos[role] = {
            "ssh_url": repo["ssh_url"],
            "local_path": str((workspace / repo["local_path"]).resolve()),
            "purpose": repo.get("purpose", ""),
        }
    registry = {
        "$schema": "./repo-registry.schema.json",
        "projects": {
            slug: {
                "clone_base_path": str(workspace),
                "stack_selection_mode": "auto_from_registry",
                "stack": cfg["stack"],
                "repos": repos,
                "branch_strategy": {
                    "development": "develop",
                    "release_prefix": "release/",
                    "production": "main",
                },
                "github": {
                    "api_auth_env": "GITHUB_TOKEN",
                    "auto_merge_to_develop": True,
                    "human_approval_required_for_main": True,
                },
                "worktrees": {"root": str(workspace / ".worktrees")},
            }
        },
    }
    if cfg.get("local_env"):
        registry["projects"][slug]["local_env"] = cfg["local_env"]
    (omni_dir / "orchestrator.config.json").write_text(json.dumps(registry, indent=2) + "\n")
    for schema in (
        Path.home() / ".config/opencode/instructions/repo-registry.schema.json",
        Path.home() / ".config/opencode/repo-registry.schema.json",
        REPO_ROOT / ".omni/repo-registry.schema.json",
    ):
        if schema.is_file():
            (omni_dir / "repo-registry.schema.json").write_text(schema.read_text())
            break

    tiers = cfg.get("tiers") or {}
    oc_path = workspace / "opencode.json"
    try:
        oc = json.loads(oc_path.read_text()) if oc_path.is_file() else {}
    except Exception:  # noqa: BLE001
        oc = {}
    oc["$schema"] = "https://opencode.ai/config.json"
    oc["default_agent"] = "omni-orchestrator"
    if tiers.get("t2"):
        oc["model"] = tiers["t2"]
    if tiers.get("t3"):
        oc["small_model"] = tiers["t3"]
    oc.pop("permission", None)
    oc.update(permissions_template())
    oc_path.write_text(json.dumps(oc, indent=2) + "\n")
    strip_agent_permissions(Path.home() / ".config/opencode/agents")
    strip_agent_permissions(workspace / ".opencode/agent")


def container_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    raw = cfg.get("container") or {}
    if not isinstance(raw, dict):
        raw = {}
    name = raw.get("name") or f"omni-{cfg['project']}"
    return {
        "enabled": bool(raw.get("enabled", True)),
        "name": name,
        "image": raw.get("image") or "debian:trixie-slim",
        "memory": raw.get("memory") or "4g",
        "cpus": str(raw.get("cpus") or "2"),
    }


def ensure_container(workspace: Path, cfg: dict[str, Any], env_file: Path) -> None:
    c = container_settings(cfg)
    if not c["enabled"]:
        print("[i] project container disabled by config")
        return
    if not shutil_which("docker"):
        raise ProjectError("docker CLI not found in PATH")
    env_hash = hashlib.sha256(env_file.read_bytes()).hexdigest() if env_file.is_file() else ""
    exists = subprocess.run(
        ["docker", "inspect", c["name"]], capture_output=True, text=True, check=False
    ).returncode == 0
    if exists:
        old_hash = subprocess.run(
            ["docker", "inspect", "-f", '{{index .Config.Labels "omni.env_sha256"}}', c["name"]],
            capture_output=True, text=True, check=False,
        ).stdout.strip()
        if old_hash != env_hash:
            print(f"[i] project env changed; recreating container {c['name']}")
            subprocess.run(["docker", "rm", "-f", c["name"]], check=True)
        else:
            state = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Running}}", c["name"]],
                capture_output=True, text=True, check=False,
            ).stdout.strip()
            if state != "true":
                subprocess.run(["docker", "start", c["name"]], check=True)
            print(f"[ok] project container present: {c['name']}")
            return
    home = Path.home()
    uid = os.getuid()
    gid = os.getgid()
    share_dir = home / ".local/share/opencode"
    state_dir = home / ".local/state"
    cache_dir = home / ".cache"
    for directory in (share_dir, state_dir, cache_dir):
        directory.mkdir(parents=True, exist_ok=True)
    cmd = [
        "docker", "run", "-d",
        "--name", c["name"],
        "--restart", "unless-stopped",
        "--user", f"{uid}:{gid}",
        "--workdir", "/workspace",
        "--env", "HOME=/home/debian",
        "--mount", f"type=bind,src={workspace},dst=/workspace",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--memory", c["memory"],
        "--cpus", c["cpus"],
        "--pids-limit", "512",
        "--init",
        "--label", f"omni.project={cfg['project']}",
        "--label", f"omni.env_sha256={env_hash}",
    ]
    oc_bin = home / ".opencode/bin/opencode"
    if oc_bin.is_file():
        cmd += ["--mount", f"type=bind,src={oc_bin},dst=/usr/local/bin/opencode,readonly"]
    oc_cfg = home / ".config/opencode"
    if oc_cfg.is_dir():
        cmd += ["--mount", f"type=bind,src={oc_cfg},dst=/home/debian/.config/opencode"]
    cmd += ["--mount", f"type=bind,src={share_dir},dst=/home/debian/.local/share/opencode"]
    cmd += ["--mount", f"type=bind,src={state_dir},dst=/home/debian/.local/state"]
    cmd += ["--mount", f"type=bind,src={cache_dir},dst=/home/debian/.cache"]
    if env_file.is_file():
        cmd += ["--env-file", str(env_file)]
    cmd += [c["image"], "sleep", "infinity"]
    print(f"[i] creating project container {c['name']} from {c['image']}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise ProjectError(f"docker run failed: {proc.stderr.strip()[:500]}")
    print(f"[ok] project container created: {c['name']}")


def shutil_which(name: str) -> str | None:
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def cmd_validate(cfg: dict[str, Any]) -> int:
    errors = validate_project(cfg)
    if errors:
        print("[x] project config validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    print(f"[ok] project config valid: {cfg['project']}")
    return 0


def cmd_plan(cfg: dict[str, Any], config_path: Path) -> int:
    errors = validate_project(cfg)
    if errors:
        print("[x] project config validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    workspace = workspace_path(cfg)
    c = container_settings(cfg)
    print(f"Project plan: {cfg['project']}")
    print(f"  config:    {config_path}")
    print(f"  workspace: {workspace}")
    for role, repo in cfg["repos"].items():
        dest = workspace / repo["local_path"]
        state = "present" if (dest / ".git").is_dir() else ("exists-non-git" if dest.exists() else "clone")
        branch = f" branch={repo['branch']}" if repo.get("branch") else ""
        print(f"  repo {role}: {repo['ssh_url']}{branch} -> {dest} ({state})")
    print(f"  omni:      .omni/project.json, .omni/orchestrator.config.json, .omni/tiers.json")
    print(f"  opencode:  {workspace / 'opencode.json'} (sandbox permissions)")
    if c["enabled"]:
        print(f"  container: {c['name']} image={c['image']} memory={c['memory']} cpus={c['cpus']}")
    else:
        print("  container: disabled")
    print("  writes:    none (plan only)")
    return 0


def cmd_apply(cfg: dict[str, Any], config_path: Path, yes: bool,
              no_container: bool = False) -> int:
    errors = validate_project(cfg)
    if errors:
        print("[x] project config validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    workspace = workspace_path(cfg)
    print(f"Project apply: {cfg['project']} -> {workspace}")
    if not yes:
        try:
            answer = input("Type 'yes' to create the project workspace: ").strip()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("[i] aborted; nothing changed")
            return 1
    try:
        write_project_files(workspace, cfg, config_path)
        secrets_dir = workspace / ".omni-local"
        sync_env_file(workspace, cfg)
        env = parse_env_file(secrets_dir / "env")
        for role, repo in cfg["repos"].items():
            dest = workspace / repo["local_path"]
            print(f"[i] repository {role}: {dest}")
            clone_repo(repo, dest, secrets_dir, env)
        if not no_container:
            ensure_container(workspace, cfg, workspace / ".omni-local/env")
        else:
            print("[i] project container skipped (--no-container)")
    except (ProjectError, subprocess.SubprocessError) as exc:
        print(f"[x] project apply failed: {exc}", file=sys.stderr)
        return 1
    print(f"[ok] project workspace ready: {workspace}")
    print(f"     next: cd {workspace} && set env from .omni-local/env, then run opencode")
    return 0


def cmd_sync_env(cfg: dict[str, Any], source: str | None) -> int:
    errors = validate_project(cfg)
    if errors:
        print("[x] project config validation failed:", file=sys.stderr)
        for err in errors:
            print(f"    - {err}", file=sys.stderr)
        return 1
    workspace = workspace_path(cfg)
    try:
        sync_env_file(workspace, cfg, source_override=source)
    except ProjectError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Provision a project workspace/container on the Omni VM.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("validate", "plan", "apply"):
        p = sub.add_parser(name)
        p.add_argument("--config", required=True)
        if name == "apply":
            p.add_argument("--yes", action="store_true")
            p.add_argument("--no-container", action="store_true")
    p_env = sub.add_parser("sync-env", help="copy secrets.env_file to .omni-local/env")
    p_env.add_argument("--config", required=True)
    p_env.add_argument("--env-file", help="override secrets.env_file source path")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.config).expanduser().resolve()
    try:
        cfg = load_json(path)
    except ProjectError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        return cmd_validate(cfg)
    if args.command == "plan":
        return cmd_plan(cfg, path)
    if args.command == "sync-env":
        return cmd_sync_env(cfg, args.env_file)
    return cmd_apply(cfg, path, yes=args.yes, no_container=args.no_container)


if __name__ == "__main__":
    sys.exit(main())
