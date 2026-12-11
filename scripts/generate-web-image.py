#!/usr/bin/env python3
"""Generate web-ready images with Seedream 5.5 via OpenCode Zen.

The image model is a non-text Zen model; it is NOT selectable as an agent model.
This script is the bridge: it calls Zen's image endpoint with the existing
OPENCODE_ZEN_API_KEY (or OPENCODE_API_KEY) and saves the result.

Usage:
  python3 scripts/generate-web-image.py \
    --prompt "minimal hero image for a geospatial SaaS, cool palette, no text" \
    --size 1K --aspect 16:9 --count 1 \
    --out public/images/hero --alt "Abstract map layers"

  --size 1K|2K          resolution tier (default 1K)
  --aspect W:H          common web aspect: 1:1, 16:9, 4:3, 3:2, 4:5, 9:16 (default 16:9)
  --count N             number of images (default 1, max 4)
  --out PATH            output prefix (images: PATH-1.png, PATH-2.png, ...)
  --alt TEXT            alt text stored in the JSON sidecar
  --dry-run             print the request (no network, no key)
  --model ID            default seedream-5.5

Environment:
  OPENCODE_ZEN_API_KEY  Zen key (preferred); OPENCODE_API_KEY is accepted as fallback.
  OPENCODE_IMAGE_BASE_URL  override the endpoint base (default Zen OpenRouter images).
  OPENCODE_IMAGE_MODEL     override the model id.

Cost estimate (Zen list prices, verify in the console): 1K $0.02/image,
2K $0.035/image. Failed requests are not expected to be billed; confirm in Zen.
"""

import argparse
import base64
import json
import os
import struct
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_BASE = os.environ.get(
    "OPENCODE_IMAGE_BASE_URL",
    "https://opencode.ai/inference/openrouter/api/v1",
)
DEFAULT_MODEL = os.environ.get("OPENCODE_IMAGE_MODEL", "seedream-5.5")
ASPECTS = {
    "1:1": (1024, 1024),
    "16:9": (1280, 720),
    "4:3": (1152, 864),
    "3:2": (1152, 768),
    "4:5": (896, 1120),
    "9:16": (720, 1280),
}
COST = {"1K": 0.02, "2K": 0.035}


def png_size(path: str) -> str | None:
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", head[16:24])
            return f"{w}x{h}"
    except Exception:
        pass
    return None


def dimensions(size: str, aspect: str) -> tuple[int, int]:
    w, h = ASPECTS[aspect]
    if size == "2K":
        w, h = w * 2, h * 2
    return w, h


def main() -> int:
    p = argparse.ArgumentParser(description="Generate web images with Seedream 5.5 via OpenCode Zen.")
    p.add_argument("--prompt", required=True, help="image prompt")
    p.add_argument("--size", choices=["1K", "2K"], default="1K")
    p.add_argument("--aspect", choices=sorted(ASPECTS), default="16:9")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--out", default="public/images/image")
    p.add_argument("--alt", default="")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.count < 1 or args.count > 4:
        print("ERROR: --count must be 1..4", file=sys.stderr)
        return 2
    width, height = dimensions(args.size, args.aspect)
    url = DEFAULT_BASE.rstrip("/") + "/images/generations"
    body = {
        "model": args.model,
        "prompt": args.prompt,
        "n": args.count,
        "resolution": args.size,
        "aspect_ratio": args.aspect,
    }

    if args.dry_run:
        print(json.dumps({"url": url, "body": body, "cost_estimate_usd": args.count * COST[args.size]}, indent=2))
        return 0

    key = os.environ.get("OPENCODE_ZEN_API_KEY") or os.environ.get("OPENCODE_API_KEY")
    if not key:
        print("ERROR: OPENCODE_ZEN_API_KEY is not set", file=sys.stderr)
        return 2

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "opencode/1.18.35",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:800]
        print(f"ERROR: HTTP {e.code} from image endpoint: {detail}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - surface the real error
        print(f"ERROR: image request failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    items = payload.get("data") or payload.get("images") or []
    if not items:
        print(f"ERROR: no image data in response: {json.dumps(payload)[:800]}", file=sys.stderr)
        return 1

    out = args.out
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)

    files = []
    for i, item in enumerate(items, 1):
        target = f"{out}-{i}.png"
        if isinstance(item, dict) and item.get("b64_json"):
            with open(target, "wb") as f:
                f.write(base64.b64decode(item["b64_json"]))
        elif isinstance(item, dict) and item.get("url"):
            with urllib.request.urlopen(item["url"], timeout=180) as r, open(target, "wb") as f:
                f.write(r.read())
        else:
            print(f"ERROR: unrecognised image item {i}", file=sys.stderr)
            return 1
        files.append(target)

    meta = {
        "model": args.model,
        "prompt": args.prompt,
        "requested_size": f"{width}x{height}",
        "resolution": args.size,
        "aspect": args.aspect,
        "actual_sizes": {f: png_size(f) for f in files},
        "count": len(files),
        "files": files,
        "alt": args.alt,
        "cost_estimate_usd": round(len(files) * COST[args.size], 4),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": "OpenCode Zen image API",
    }
    with open(f"{out}.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    print(json.dumps({"files": files, "metadata": f"{out}.json", "cost_estimate_usd": meta["cost_estimate_usd"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
