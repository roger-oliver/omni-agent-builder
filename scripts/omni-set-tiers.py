#!/usr/bin/env python3
"""Copy/refresh project-local Omni agents and apply per-project T1/T2/T3 models.

A project's model tier selection lives in `.omni/tiers.json`:

    {"t1": "kimi-code/k3.1-pro",
     "t2": "opencode/deepseek-v4.1-flash",
     "t3": "opencode/deepseek-v4.1-flash"}

The helper copies the 42 Omni agent files from the installed/global set (or a
source checkout) into `<project>/.opencode/agent/` and rewrites only the
`model:` line according to the manifest `omni-tier-agents.json`. Extra project
agents are preserved. It also sets `model` (T2) and `small_model` (T3) in
`<project>/opencode.json`.

Usage:
  omni-set-tiers.py [project-dir] [--tiers PATH] [--source DIR]
                    [--check] [--dry-run] [--verify-models]
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST_PATH = HERE / "omni-tier-agents.json"
MODEL_LINE = re.compile(r"^model: .*$", re.M)
MODEL_ID = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+$")


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise SystemExit(f"[x] manifest not found: {MANIFEST_PATH}")
    data = json.loads(MANIFEST_PATH.read_text())
    for key in ("t1", "t2", "t3", "image"):
        if not isinstance(data.get(key), list):
            raise SystemExit(f"[x] manifest missing list: {key}")
    return data


def load_tiers(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"[x] tiers file not found: {path}")
    try:
        data = json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"[x] invalid tiers JSON {path}: {exc}")
    for key in ("t1", "t2", "t3"):
        value = data.get(key)
        if not isinstance(value, str) or not MODEL_ID.match(value.strip()):
            raise SystemExit(f"[x] tiers.{key} must be provider/model, got: {value!r}")
        data[key] = value.strip()
    return data


def find_source(override: str | None, manifest: dict) -> Path:
    candidates = []
    if override:
        candidates.append(Path(override).expanduser().resolve())
    candidates.extend([
        Path.home() / ".config/opencode/agents",
        HERE.parent / ".opencode" / "agent",
        HERE / "agents",
    ])
    needed = set(manifest["t1"] + manifest["t2"] + manifest["t3"] + manifest["image"])
    for cand in candidates:
        if cand.is_dir():
            missing = [n for n in sorted(needed) if not (cand / f"{n}.md").is_file()]
            if not missing:
                return cand
    print("[x] could not find a complete Omni agent source directory.", file=sys.stderr)
    for cand in candidates:
        print(f"    checked: {cand}", file=sys.stderr)
    raise SystemExit(2)


def tier_map(manifest: dict, tiers: dict) -> dict[str, tuple[str, str]]:
    mapping = {}
    for name in manifest["t1"]:
        mapping[name] = ("t1", tiers["t1"])
    for name in manifest["t2"]:
        mapping[name] = ("t2", tiers["t2"])
    for name in manifest["t3"]:
        mapping[name] = ("t3", tiers["t3"])
    for name in manifest["image"]:
        mapping[name] = ("image", tiers["t2"])
    return mapping


def read_env_file(path: Path) -> dict[str, str]:
    env = {}
    if not path.is_file():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def verify_models(project: Path, tiers: dict) -> list[str]:
    env = os.environ.copy()
    env.update(read_env_file(project / ".omni-local" / "env"))
    try:
        proc = subprocess.run(
            ["opencode", "models"],
            cwd=str(project),
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
    except FileNotFoundError:
        return ["opencode CLI not found in PATH"]
    except subprocess.TimeoutExpired:
        return ["opencode models timed out"]
    if proc.returncode != 0:
        return [f"opencode models exited {proc.returncode}: {proc.stderr.strip()[:200]}"]
    available = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    errors = []
    for tier in ("t1", "t2", "t3"):
        if tiers[tier] not in available:
            errors.append(f"{tiers[tier]} (tiers.{tier}) is not in `opencode models`")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply per-project Omni model tiers.")
    ap.add_argument("project_dir", nargs="?", default=".")
    ap.add_argument("--tiers", help="tiers JSON (default: <project>/.omni/tiers.json)")
    ap.add_argument("--source", help="agent source directory (default: global install/repo)")
    ap.add_argument("--check", action="store_true", help="verify only; no writes")
    ap.add_argument("--dry-run", action="store_true", help="show actions; no writes")
    ap.add_argument("--verify-models", action="store_true", help="check models via opencode models")
    args = ap.parse_args()

    project = Path(args.project_dir).expanduser().resolve()
    tiers_path = Path(args.tiers).expanduser().resolve() if args.tiers else project / ".omni" / "tiers.json"
    manifest = load_manifest()
    tiers = load_tiers(tiers_path)
    mapping = tier_map(manifest, tiers)

    if args.check:
        errors = []
        agent_dir = project / ".opencode" / "agent"
        for name, (tier, model) in sorted(mapping.items()):
            p = agent_dir / f"{name}.md"
            if not p.is_file():
                errors.append(f"{name}: missing project agent file")
                continue
            m = MODEL_LINE.search(p.read_text())
            if not m or m.group(0) != f"model: {model}":
                errors.append(f"{name}: expected model {model}, got {m.group(0) if m else 'none'}")
        oc_path = project / "opencode.json"
        if oc_path.exists():
            try:
                oc = json.loads(oc_path.read_text())
            except Exception as exc:  # noqa: BLE001
                errors.append(f"opencode.json invalid: {exc}")
                oc = {}
            if oc.get("model") != tiers["t2"]:
                errors.append(f"opencode.json model: expected {tiers['t2']}, got {oc.get('model')!r}")
            if oc.get("small_model") != tiers["t3"]:
                errors.append(f"opencode.json small_model: expected {tiers['t3']}, got {oc.get('small_model')!r}")
        else:
            errors.append("opencode.json missing")
        if args.verify_models:
            errors.extend(verify_models(project, tiers))
        if errors:
            print("[x] tier check failed:")
            for e in errors:
                print(f"    {e}")
            return 1
        print(f"[ok] tiers in sync ({len(mapping)} agents; t1={tiers['t1']} t2={tiers['t2']} t3={tiers['t3']})")
        return 0

    source = find_source(args.source, manifest)
    print(f"project: {project}")
    print(f"source:  {source}")
    print(f"tiers:   t1={tiers['t1']} t2={tiers['t2']} t3={tiers['t3']}")
    if args.dry_run:
        print(f"[dry-run] would copy/rewrite {len(mapping)} agents into {project / '.opencode' / 'agent'}")
        print(f"[dry-run] would set opencode.json model={tiers['t2']} small_model={tiers['t3']}")
        if args.verify_models:
            errors = verify_models(project, tiers)
            if errors:
                print("[x] model verification failed:")
                for e in errors:
                    print(f"    {e}")
                return 1
        return 0

    agent_dir = project / ".opencode" / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    for name, (_tier, model) in sorted(mapping.items()):
        src = source / f"{name}.md"
        text = src.read_text()
        if not MODEL_LINE.search(text):
            raise SystemExit(f"[x] {src} has no model: line")
        (agent_dir / f"{name}.md").write_text(MODEL_LINE.sub(f"model: {model}", text, count=1))

    oc_path = project / "opencode.json"
    if oc_path.exists():
        try:
            oc = json.loads(oc_path.read_text())
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"[x] invalid opencode.json: {exc}")
    else:
        oc = {"$schema": "https://opencode.ai/config.json", "default_agent": "omni-orchestrator"}
    oc.setdefault("$schema", "https://opencode.ai/config.json")
    oc.setdefault("default_agent", "omni-orchestrator")
    oc["model"] = tiers["t2"]
    oc["small_model"] = tiers["t3"]
    oc_path.write_text(json.dumps(oc, indent=2) + "\n")

    print(f"[ok] wrote {len(mapping)} project agents to {agent_dir}")
    print(f"[ok] updated {oc_path} (model={tiers['t2']}, small_model={tiers['t3']})")
    if args.verify_models:
        errors = verify_models(project, tiers)
        if errors:
            print("[x] model verification failed:")
            for e in errors:
                print(f"    {e}")
            return 1
        print("[ok] model verification passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
