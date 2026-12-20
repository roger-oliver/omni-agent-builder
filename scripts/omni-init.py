#!/usr/bin/env python3
"""Bootstrap an Omni project on a ready base VM.

This first implementation covers the project-bootstrap/validation core:
  * asks the project questions or reads --answers JSON;
  * validates answers, secrets, existing SSH keys, ports, and execution docs;
  * scaffolds .omni/project.yaml, .omni/tiers.json, the repo registry,
    project-local agents, permissions, and opencode.json;
  * optionally clones the four repositories.

VM creation (Proxmox API / local KVM) is a separate provider layer; run this
on a ready base Omni VM with --skip-vm until that layer is added.

By default it is a dry-run. Use --apply to write/clone. Secrets live in
<project>/.omni-local/ (env + existing SSH keys) and are never printed.
"""
import argparse
import json
import os
import re
import socket
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

DEFAULT_TIERS = {
    "t1": "kimi-code/k3.1-pro",
    "t2": "opencode/deepseek-v4.1-flash",
    "t3": "opencode/deepseek-v4.1-flash",
}
ROLE_DIRS = {
    "decision_logs": "decision_logs",
    "backend": "backend",
    "frontend": "frontend",
    "ui_design": "ui_ux",
}
REPO_PURPOSES = {
    "decision_logs": "requirements, ADRs, RTM, QA, release notes",
    "backend": "API and database",
    "frontend": "web application",
    "ui_design": "wireframes, UX flows, design tokens, accessibility",
}
SSH_URL = re.compile(r"^(git@[A-Za-z0-9._-]+:[A-Za-z0-9._/-]+|ssh://[^\s]+)$")
MODEL_ID = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+$")


def err(msg: str) -> None:
    print(f"[x] {msg}", file=sys.stderr)


def load_answers_file(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"[x] invalid answers JSON {path}: {exc}")


def interactive_answers(args) -> dict:
    def ask(label: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        value = input(f"{label}{suffix}: ").strip()
        return value or default

    product = args.project or ask("Product name")
    purpose = ask("One-line purpose", "A software product")
    backend = ask("Backend stack", "rust")
    frontend = ask("Frontend stack", "vue")
    database = ask("Database", "postgres")
    repos = {}
    for role in ("decision_logs", "backend", "frontend", "ui_design"):
        repos[role] = ask(f"{role} repo SSH URL")
    provider = args.provider or ask("VM provider (proxmox/local)", "proxmox")
    port_range = ask("Reserved port range", "18100-18199")
    proto = ask("Prototype HTTP port", "18100")
    api = ask("API port", "18101")
    deploy = {}
    for env_name in ("dev", "prod"):
        host = ask(f"{env_name} deploy SSH host (blank to skip)")
        if host:
            deploy[env_name] = {
                "ssh_host": host,
                "ssh_user": ask(f"{env_name} SSH user", "deploy"),
                "ssh_port": int(ask(f"{env_name} SSH port", "22")),
                "kube_context": ask(f"{env_name} kube context", env_name),
            }
            if env_name == "prod":
                deploy[env_name]["approval"] = "human"
    tiers = {
        "t1": ask("T1 model", DEFAULT_TIERS["t1"]),
        "t2": ask("T2 model", DEFAULT_TIERS["t2"]),
        "t3": ask("T3 model", DEFAULT_TIERS["t3"]),
    }
    doc = ask("Execution-ready doc path", "decision_logs/docs/execution/feature.md")
    return {
        "product": product,
        "purpose": purpose,
        "stack": {"backend": backend, "frontend": frontend, "database": database},
        "repos": repos,
        "provider": provider,
        "ports": {
            "range": port_range,
            "prototype_http": int(proto),
            "api": int(api),
        },
        "deploy": deploy,
        "tiers": tiers,
        "execution_doc": doc,
    }


def normalize_answers(raw: dict, args) -> dict:
    data = {
        "product": raw.get("product") or args.project or "",
        "purpose": raw.get("purpose", ""),
        "stack": raw.get("stack") or {},
        "repos": raw.get("repos") or {},
        "provider": args.provider or raw.get("provider") or "proxmox",
        "ports": raw.get("ports") or {},
        "deploy": raw.get("deploy") or {},
        "tiers": raw.get("tiers") or dict(DEFAULT_TIERS),
        "execution_doc": raw.get("execution_doc", ""),
    }
    tiers = data["tiers"]
    for key in ("t1", "t2", "t3"):
        tiers.setdefault(key, DEFAULT_TIERS[key])
    return data


def validate_answers(a: dict, project: Path) -> list[str]:
    errors: list[str] = []
    if not a["product"]:
        errors.append("product name is required")
    stack = a["stack"]
    for key in ("backend", "frontend", "database"):
        if not str(stack.get(key, "")).strip():
            errors.append(f"stack.{key} is required")
    for role in ROLE_DIRS:
        url = a["repos"].get(role, "")
        if not url:
            errors.append(f"repos.{role} is required")
        elif not SSH_URL.match(url):
            errors.append(f"repos.{role} is not a valid git URL: {url}")
    if a["provider"] not in ("proxmox", "local"):
        errors.append("provider must be proxmox or local")
    pr = a["ports"].get("range", "")
    m = re.match(r"^(\d+)-(\d+)$", str(pr))
    if not m:
        errors.append(f"ports.range must be NNNN-NNNN, got {pr!r}")
    else:
        lo, hi = int(m.group(1)), int(m.group(2))
        if not (1 <= lo <= hi <= 65535):
            errors.append("ports.range is out of range")
    for key in ("prototype_http", "api"):
        try:
            p = int(a["ports"].get(key, 0))
            if not (1 <= p <= 65535):
                errors.append(f"ports.{key} is out of range")
        except Exception:  # noqa: BLE001
            errors.append(f"ports.{key} must be an integer")
    for key in ("t1", "t2", "t3"):
        if not MODEL_ID.match(str(a["tiers"].get(key, ""))):
            errors.append(f"tiers.{key} must be provider/model")
    deploy = a["deploy"]
    for env_name in ("dev", "prod"):
        d = deploy.get(env_name)
        if d:
            if not d.get("ssh_host") or not d.get("ssh_user"):
                errors.append(f"deploy.{env_name} needs ssh_host and ssh_user")
            try:
                port = int(d.get("ssh_port", 22))
                if not (1 <= port <= 65535):
                    errors.append(f"deploy.{env_name}.ssh_port is out of range")
            except Exception:  # noqa: BLE001
                errors.append(f"deploy.{env_name}.ssh_port must be an integer")
    doc = a.get("execution_doc")
    if doc:
        doc_path = Path(doc).expanduser()
        if not doc_path.is_absolute():
            doc_path = project / doc_path
        if not doc_path.is_file():
            errors.append(f"execution-ready doc not found: {doc_path}")
    return errors


def check_execution_doc(path: Path) -> list[str]:
    text = path.read_text()
    if not text.strip():
        return [f"execution-ready doc is empty: {path}"]
    errors = []
    in_open = False
    content = []
    for line in text.splitlines():
        if re.match(r"^#{1,6}\s+", line):
            if in_open:
                break
            if re.match(r"^#{1,6}\s+Open Questions\b", line, re.I):
                in_open = True
            continue
        if in_open and line.strip():
            content.append(line.strip())
    meaningful = [c for c in content if c.lower() not in ("none", "none.", "n/a", "- none")]
    if meaningful:
        errors.append(f"execution-ready doc has unresolved Open Questions: {path}")
    return errors


def check_ports(a: dict) -> list[str]:
    errors = []
    for key in ("prototype_http", "api"):
        port = int(a["ports"][key])
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", port))
        except OSError as exc:
            errors.append(f"port {port} ({key}) is not free on 127.0.0.1: {exc}")
    return errors


def parse_env(path: Path) -> dict:
    env = {}
    if not path.is_file():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def required_env(a: dict, skip_vm: bool) -> list[str]:
    keys = ["KIMI_API_KEY", "OPENCODE_ZEN_API_KEY", "GITHUB_TOKEN"]
    if a["provider"] == "proxmox" and not skip_vm:
        keys += ["PROXMOX_VE_ENDPOINT", "PROXMOX_VE_API_TOKEN"]
    return keys


def check_secrets(a: dict, project: Path, skip_vm: bool) -> list[str]:
    errors = []
    secret_dir = project / ".omni-local"
    env_path = secret_dir / "env"
    ssh_dir = secret_dir / "ssh"
    if not secret_dir.is_dir():
        return [f"missing {secret_dir} (create it with mode 700, env, and existing SSH keys)"]
    if not ssh_dir.is_dir():
        errors.append(f"missing {ssh_dir}")
    env = parse_env(env_path)
    missing = [k for k in required_env(a, skip_vm) if not env.get(k)]
    if missing:
        errors.append("missing keys in .omni-local/env: " + ", ".join(missing))
    for path, label in ((env_path, "env"),):
        if path.is_file():
            mode = stat.S_IMODE(path.stat().st_mode)
            if mode & 0o077:
                errors.append(f"{label} must not be group/world accessible (mode {oct(mode)})")
    if secret_dir.is_dir():
        mode = stat.S_IMODE(secret_dir.stat().st_mode)
        if mode & 0o077:
            errors.append(f".omni-local must be mode 700 (got {oct(mode)})")
    if ssh_dir.is_dir():
        privates = [p for p in ssh_dir.iterdir() if p.is_file() and not p.name.endswith(".pub")]
        valid = []
        for p in privates:
            if not Path(str(p) + ".pub").is_file():
                continue
            mode = stat.S_IMODE(p.stat().st_mode)
            if mode & 0o077:
                errors.append(f"SSH key {p.name} must be mode 600")
            else:
                valid.append(p)
        if not valid:
            errors.append("no existing SSH key pair in .omni-local/ssh/ (private key + .pub, mode 600); keys are not generated")
    for role, directory in ROLE_DIRS.items():
        repo = project / directory
        if secret_dir == repo or repo in secret_dir.parents:
            errors.append(f".omni-local must not be inside repo {role}")
    if (project / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(project), "ls-files", "--", ".omni-local"],
                capture_output=True, text=True, check=False,
            )
            if proc.returncode != 0:
                errors.append(f"could not check tracked .omni-local files: {proc.stderr.strip()}")
            elif proc.stdout.strip():
                tracked = ", ".join(proc.stdout.splitlines()[:5])
                errors.append(f".omni-local contains tracked files: {tracked}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"could not check tracked .omni-local files: {exc}")
    return errors


def append_ignore_line(path: Path, line: str) -> None:
    existing = path.read_text() if path.exists() else ""
    if line in existing.splitlines():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(line + "\n")


def ensure_git_exclude(project: Path, apply: bool) -> list[str]:
    """If the project root is a git repo, ensure .omni-local/ is ignored."""
    if not (project / ".git").exists():
        return []
    try:
        proc = subprocess.run(
            ["git", "-C", str(project), "check-ignore", "-q", ".omni-local"],
            capture_output=True,
        )
        if proc.returncode == 0:
            return []
        if not apply:
            return ["project root is a git repo and .omni-local/ is not ignored"]
        exclude = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "--git-path", "info/exclude"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        exclude_path = Path(exclude)
        if not exclude_path.is_absolute():
            exclude_path = project / exclude_path
        append_ignore_line(exclude_path, ".omni-local/")
        append_ignore_line(project / ".gitignore", ".omni-local/")
        return []
    except Exception as exc:  # noqa: BLE001
        return [f"could not ensure .omni-local/ git exclusion: {exc}"]


def yaml_scalar(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value))


def yaml_dump(data, indent: int = 0) -> list[str]:
    lines = []
    pad = " " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            if value:
                lines.append(f"{pad}{key}:")
                lines.extend(yaml_dump(value, indent + 2))
            else:
                lines.append(f"{pad}{key}: {{}}")
        elif isinstance(value, list):
            lines.append(f"{pad}{key}:")
            for item in value:
                lines.append(f"{pad}  - {yaml_scalar(item)}")
        else:
            lines.append(f"{pad}{key}: {yaml_scalar(value)}")
    return lines


def write_project_yaml(project: Path, a: dict) -> None:
    payload = {
        "product": a["product"],
        "purpose": a.get("purpose", ""),
        "stack": a["stack"],
        "repos": a["repos"],
        "ports": a["ports"],
        "deploy": a["deploy"],
        "tiers": a["tiers"],
    }
    (project / ".omni" / "project.yaml").write_text("\n".join(yaml_dump(payload)) + "\n")


def write_registry(project: Path, a: dict) -> None:
    repos = {}
    for role, directory in ROLE_DIRS.items():
        repos[role] = {
            "ssh_url": a["repos"][role],
            "local_path": str(project / directory),
            "purpose": REPO_PURPOSES[role],
        }
    cfg = {
        "$schema": "./repo-registry.schema.json",
        "projects": {
            a["product"]: {
                "clone_base_path": str(project),
                "stack_selection_mode": "auto_from_registry",
                "stack": a["stack"],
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
                "worktrees": {"root": str(project / ".worktrees")},
            }
        },
    }
    (project / ".omni" / "orchestrator.config.json").write_text(json.dumps(cfg, indent=2) + "\n")


def find_script(name: str) -> Path | None:
    for cand in (HERE / name, REPO_ROOT / "scripts" / name, Path.home() / ".config/opencode" / name):
        if cand.is_file():
            return cand
    return None


def copy_schema(project: Path) -> None:
    for cand in (
        Path.home() / ".config/opencode/instructions/repo-registry.schema.json",
        REPO_ROOT / ".omni/repo-registry.schema.json",
    ):
        if cand.is_file():
            (project / ".omni/repo-registry.schema.json").write_text(cand.read_text())
            return


def run_set_tiers(project: Path, args) -> int:
    script = find_script("omni-set-tiers.py")
    if not script:
        err("omni-set-tiers.py not found")
        return 1
    cmd = [sys.executable, str(script), str(project)]
    if args.agents_source:
        cmd += ["--source", args.agents_source]
    if args.verify_models:
        cmd.append("--verify-models")
    proc = subprocess.run(cmd)
    return proc.returncode


def run_permissions(project: Path) -> int:
    script = find_script("omni-refresh-permissions.py")
    if not script:
        err("omni-refresh-permissions.py not found (run scripts/install.sh)")
        return 1
    return subprocess.run([sys.executable, str(script), str(project)]).returncode


def clone_repos(project: Path, a: dict, apply: bool, skip_repos: bool) -> list[str]:
    errors = []
    if skip_repos:
        print("[i] repositories: skipped (--skip-repos)")
        return errors
    ssh_key = None
    ssh_dir = project / ".omni-local" / "ssh"
    if ssh_dir.is_dir():
        for p in sorted(ssh_dir.iterdir()):
            if p.is_file() and not p.name.endswith(".pub") and Path(str(p) + ".pub").is_file():
                ssh_key = p
                break
    env = os.environ.copy()
    if ssh_key:
        env["GIT_SSH_COMMAND"] = f"ssh -i {ssh_key} -o IdentitiesOnly=yes"
    for role, directory in ROLE_DIRS.items():
        url = a["repos"][role]
        dest = project / directory
        if dest.exists():
            if not (dest / ".git").exists():
                errors.append(f"{dest} exists but is not a git repository")
                continue
            remote = subprocess.run(
                ["git", "-C", str(dest), "remote", "get-url", "origin"],
                capture_output=True, text=True,
            ).stdout.strip()
            if remote != url:
                errors.append(f"{dest} origin mismatch: {remote} != {url}")
            else:
                print(f"[ok] repository present: {directory}")
            continue
        if not apply:
            print(f"[dry-run] would clone {url} -> {dest}")
            continue
        print(f"[i] cloning {url} -> {dest}")
        proc = subprocess.run(["git", "clone", url, str(dest)], env=env)
        if proc.returncode != 0:
            errors.append(f"git clone failed for {role}: {url}")
    return errors


def vm_plan(a: dict, project: Path) -> None:
    print(f"[plan] provider: {a['provider']} (default Proxmox; local KVM/libvirt option)")
    print(f"[plan] base VM: create/use the Omni base VM, then run the project bootstrap on it")
    print(f"[plan] project: {project}")
    print("[plan] VM creation provider is the next implementation slice; use --skip-vm on a ready base VM")


def main() -> int:
    ap = argparse.ArgumentParser(description="Bootstrap an Omni project on a ready base VM.")
    ap.add_argument("project_dir", nargs="?", help="project directory (default: ~/workspace/<product>)")
    ap.add_argument("--project-dir", dest="project_dir_opt", help="project directory (overrides positional)")
    ap.add_argument("--project", help="product name")
    ap.add_argument("--answers", help="JSON answers file (non-interactive)")
    ap.add_argument("--provider", choices=["proxmox", "local"])
    ap.add_argument("--apply", action="store_true", help="write files and clone (default: dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="validate and show plan only")
    ap.add_argument("--skip-vm", action="store_true", help="use a ready base VM (no VM creation)")
    ap.add_argument("--skip-repos", action="store_true", help="do not clone repositories")
    ap.add_argument("--skip-ports", action="store_true", help="do not bind-check ports")
    ap.add_argument("--check-network", action="store_true", help="validate GitHub PAT via API")
    ap.add_argument("--verify-models", action="store_true", help="verify tier models via opencode models")
    ap.add_argument("--execution-doc", help="execution-ready document path (relative to project)")
    ap.add_argument("--agents-source", help="Omni agent source directory for omni-set-tiers")
    args = ap.parse_args()

    if args.apply and args.dry_run:
        err("choose --apply or --dry-run, not both")
        return 2
    apply = args.apply
    if not apply and not args.dry_run:
        args.dry_run = True

    raw = load_answers_file(Path(args.answers).expanduser().resolve()) if args.answers else interactive_answers(args)
    a = normalize_answers(raw, args)
    if args.execution_doc:
        a["execution_doc"] = args.execution_doc
    if not a["product"]:
        err("product name is required")
        return 2
    chosen = args.project_dir_opt or args.project_dir
    project = Path(chosen).expanduser() if chosen else Path.home() / "workspace" / a["product"]
    project = project.resolve()
    print(f"product: {a['product']}")
    print(f"project: {project}")
    print(f"provider: {a['provider']}")
    print(f"tiers: t1={a['tiers']['t1']} t2={a['tiers']['t2']} t3={a['tiers']['t3']}")

    errors = validate_answers(a, project)
    if a.get("execution_doc"):
        doc_path = Path(a["execution_doc"]).expanduser()
        if not doc_path.is_absolute():
            doc_path = project / doc_path
        if doc_path.is_file():
            errors.extend(check_execution_doc(doc_path))

    errors.extend(check_secrets(a, project, args.skip_vm))
    if not apply:
        errors.extend(ensure_git_exclude(project, False))
    if not args.skip_ports:
        try:
            errors.extend(check_ports(a))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"port check failed: {exc}")

    if args.check_network:
        env = parse_env(project / ".omni-local" / "env")
        token = env.get("GITHUB_TOKEN")
        if token:
            req = urllib.request.Request(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "omni-init",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    if resp.status != 200:
                        errors.append(f"GitHub PAT check returned HTTP {resp.status}")
            except urllib.error.HTTPError as exc:
                errors.append(f"GitHub PAT check failed: HTTP {exc.code}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"GitHub PAT check failed: {type(exc).__name__}")

    if errors:
        print("\n[x] validation failed:", file=sys.stderr)
        for e in errors:
            print(f"    - {e}", file=sys.stderr)
        return 1

    if not args.skip_vm:
        vm_plan(a, project)
        if apply:
            err("VM creation provider is not implemented yet; use --skip-vm on a ready base VM")
            return 2

    if not apply:
        print("[dry-run] validation passed; no files written")
        if not a.get("execution_doc"):
            print("[i] execution-ready doc not provided; review decision_logs before saying go")
        return 0

    if not a.get("execution_doc"):
        print("[i] execution-ready doc not provided; review decision_logs before saying go")

    git_errors = ensure_git_exclude(project, True)
    if git_errors:
        for e in git_errors:
            err(e)
        return 1
    project.mkdir(parents=True, exist_ok=True)
    for d in (".omni", ".worktrees"):
        path = project / d
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, 0o755)

    write_project_yaml(project, a)
    (project / ".omni" / "tiers.json").write_text(json.dumps(a["tiers"], indent=2) + "\n")
    write_registry(project, a)
    copy_schema(project)
    oc = project / "opencode.json"
    if not oc.exists():
        oc.write_text(json.dumps({
            "$schema": "https://opencode.ai/config.json",
            "default_agent": "omni-orchestrator",
        }, indent=2) + "\n")
    rc = run_permissions(project)
    if rc != 0:
        return rc
    rc = run_set_tiers(project, args)
    if rc != 0:
        return rc
    repo_errors = clone_repos(project, a, apply, args.skip_repos)
    if repo_errors:
        for e in repo_errors:
            err(e)
        return 1
    print("[ok] project bootstrap complete")
    print(f"     manifest: {project / '.omni/project.yaml'}")
    print(f"     registry: {project / '.omni/orchestrator.config.json'}")
    print(f"     tiers:    {project / '.omni/tiers.json'}")
    print(f"     agents:   {project / '.opencode/agent'}")
    print("     next: review decision_logs docs, then say 'go'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
