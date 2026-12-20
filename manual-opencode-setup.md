# Manual OpenCode Setup

This project intentionally does not create or modify `opencode.json` automatically. Apply the configuration manually when you are ready.

## 1. Required environment variables

Set these outside the repo, for example in your shell profile, secret manager, or process environment:

```text
GITHUB_TOKEN
XIAOMI_MIMO_API_KEY
OPENCODE_ZEN_API_KEY
```

Notes:

- `GITHUB_TOKEN` is used for GitHub API operations.
- SSH keys are still used for Git clone/fetch/push.
- `KIMI_API_KEY` authenticates the `kimi-code` provider (Kimi Code plan, used for `kimi-code/k3.1-pro`).
- `OPENCODE_ZEN_API_KEY` authenticates `opencode/deepseek-v4.1-flash` (T2/T3) and the Seedream 5.5 image model.
- `XIAOMI_MIMO_API_KEY` authenticates the `mimo` provider; MiMo is retained for optional/manual use only, not the current T1/T2/T3 allocation.
- `OPENCODE_ZEN_API_KEY` authenticates the `opencode` provider (T2/T3 and Seedream 5.5 image generation).
- Do not commit real secret values.

## 2. Model IDs

Omni uses Chinese cloud models only — no Anthropic models, no local runtimes (vLLM/Ollama/llama.cpp), and no Zen `-free` tiers (daily usage limits; data may be used for model improvement).

The configured model IDs are:

```text
kimi-code/k3.1-pro           # T1 Thinkers  - Kimi Code plan, 1M context (Pro)
opencode/deepseek-v4.1-flash # T2/T3        - $0.12/$0.48 per 1M tokens, 1M/384K
```

Every model ID must include its provider prefix. Keep these IDs in sync across agent frontmatter, `.omni/model-allocation-policy.md`, and `opencode.json`. If a configured model is unavailable, stop and ask; never substitute silently.

## 2.1 Model allocation

| Agent/work type | Model | Tier |
|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 |
| Strategy and definition | `kimi-code/k3.1-pro` | T1 |
| Design and architecture | `kimi-code/k3.1-pro` | T1 |
| UI/UX design | `kimi-code/k3.1-pro` | T1 |
| Legacy analysis | `kimi-code/k3.1-pro` | T1 |
| Security analysis (SAST/DAST, dependencies) | `kimi-code/k3.1-pro` | T1 |
| PR validation | `kimi-code/k3.1-pro` | T1 |
| Backend/frontend code generation | `opencode/deepseek-v4.1-flash` | T2 |
| Unit test generation | `opencode/deepseek-v4.1-flash` | T2 |
| QA and performance testing | `opencode/deepseek-v4.1-flash` | T2 |
| DevOps and release | `opencode/deepseek-v4.1-flash` | T2 |
| Observability | `opencode/deepseek-v4.1-flash` | T2 |
| Documentation | `opencode/deepseek-v4.1-flash` | T2 |
| Codebase exploration | `opencode/deepseek-v4.1-flash` | T3 |
| Traceability governance | `opencode/deepseek-v4.1-flash` | T3 |
| GitHub operations | `opencode/deepseek-v4.1-flash` | T3 |

Current agent defaults:

```text
solution-architect      -> kimi-code/k3.1-pro
ui-ux-designer          -> kimi-code/k3.1-pro
codebase-explorer       -> opencode/deepseek-v4.1-flash
technical-writer        -> opencode/deepseek-v4.1-flash
```

See `.omni/model-allocation-policy.md` for the complete per-agent roster, the deprecated-model list, the no-fallback rule, and the Seedream 5.5 image-generation note.

## 3. Suggested `opencode.json`

Create this manually in the repository root or merge it into your existing OpenCode config.

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "opencode/deepseek-v4.1-flash",
  "small_model": "opencode/deepseek-v4.1-flash",
  "default_agent": "omni-orchestrator",
  "provider": {
    "mimo": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "MiMo",
      "options": {
        "baseURL": "https://token-plan-ams.xiaomimimo.com/v1",
        "apiKey": "{env:XIAOMI_MIMO_API_KEY}"
      },
      "models": {
        "mimo-v2.6-pro": {
          "name": "mimo-v2.6-pro",
          "limit": { "context": 1048576, "output": 131072 },
          "modalities": { "input": ["text", "image", "video", "audio"], "output": ["text"] }
        },
        "mimo-v2.6-flash": {
          "name": "mimo-v2.6-flash",
          "limit": { "context": 1048576, "output": 131072 },
          "modalities": { "input": ["text", "image", "video", "audio"], "output": ["text"] }
        }
      }
    },
    "kimi-code": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Kimi Code",
      "options": {
        "baseURL": "https://api.kimi.ai/coding/v1",
        "apiKey": "{env:KIMI_API_KEY}"
      },
      "models": {
        "k3.1-pro": {
          "name": "Kimi K3.1 Pro",
          "limit": { "context": 1048576, "output": 131072 },
          "modalities": { "input": ["text", "image", "video"], "output": ["text"] },
          "tool_call": true,
          "reasoning": true
        }
      }
    },
    "opencode": {
      "name": "OpenCode Zen",
      "options": {
        "baseURL": "https://opencode.ai/zen/v1",
        "apiKey": "{env:OPENCODE_ZEN_API_KEY}"
      }
    }
  },
  "skills": {
    "paths": [".opencode/skills"]
  },
  "permission": {
    "read": "allow",
    "glob": "allow",
    "grep": "allow",
    "edit": "ask",
    "webfetch": "ask",
    "websearch": "ask",
    "bash": {
      "*": "ask",
      "git status*": "allow",
      "git log*": "allow",
      "git diff*": "allow",
      "git show*": "allow",
      "git fetch*": "allow",
      "git rev-parse*": "allow",
      "git ls-files*": "allow",
      "git ls-remote*": "allow",
      "git blame*": "allow",
      "git grep*": "allow",
      "git remote -v*": "allow",
      "git branch": "allow",
      "git branch --list*": "allow",
      "git branch -a*": "allow",
      "git branch -v*": "allow",
      "git tag -l*": "allow",
      "git tag --list*": "allow",
      "git stash": "allow",
      "git stash list*": "allow",
      "git stash push*": "allow",
      "git stash pop*": "allow",
      "git stash apply*": "allow",
      "git config --get*": "allow",
      "git config --list*": "allow",
      "git add*": "allow",
      "git commit*": "allow",
      "git switch*": "allow",
      "ls*": "allow",
      "pwd*": "allow",
      "cat*": "allow",
      "head*": "allow",
      "tail*": "allow",
      "wc*": "allow",
      "which*": "allow",
      "echo*": "allow",
      "file *": "allow",
      "grep*": "allow",
      "rg*": "allow",
      "python3 -m json.tool*": "allow",
      "bash -n*": "allow",
      "fish -n*": "allow",
      "mkdir*": "allow",
      "touch*": "allow",
      "git --version*": "allow",
      "python3 --version*": "allow",
      "node --version*": "allow",
      "cargo --version*": "allow",
      "dotnet --version*": "allow",
      "gh --version*": "allow",
      "git push*": "ask",
      "git push origin feature/*": "allow",
      "git push -u origin feature/*": "allow",
      "git checkout*": "ask",
      "git restore*": "ask",
      "git reset*": "ask",
      "git merge*": "ask",
      "git rebase*": "ask",
      "git clean*": "ask",
      "git branch -d*": "ask",
      "git branch -D*": "ask",
      "git tag -d*": "ask",
      "git stash drop*": "ask",
      "git stash clear*": "ask",
      "git config --global*": "ask",
      "git config --local*": "ask",
      "git remote set-url*": "ask",
      "rm *": "ask",
      "mv *": "ask",
      "cp *": "ask",
      "chmod*": "ask",
      "curl*": "ask",
      "wget*": "ask",
      "ssh*": "ask",
      "docker*": "ask",
      "pip*": "ask",
      "npm*": "ask",
      "pnpm*": "ask",
      "yarn*": "ask",
      "cargo install*": "ask",
      "dotnet tool*": "ask",
      "rm -rf*": "deny",
      "rm -fr*": "deny",
      "git push --force*": "deny",
      "git push -f*": "deny",
      "git push * --force*": "deny",
      "git push * -f*": "deny",
      "git push --delete*": "deny",
      "git push origin :*": "deny",
      "git remote add*": "deny",
      "git remote remove*": "deny",
      "git init*": "deny",
      "gh repo create*": "deny",
      "gh repo delete*": "deny",
      "gh repo edit*": "deny",
      "sudo*": "deny",
      "chown*": "deny",
      "dd *": "deny",
      "mkfs*": "deny",
      "shutdown*": "deny",
      "reboot*": "deny"
    },
    "external_directory": {
      "*": "ask",
      "~/omni-projects/**": "allow"
    }
  }
}
```

Important: OpenCode resolves permission patterns with **last matching rule wins** — put the catch-all `"*"` first and specific overrides (including denies) after it. See `.omni/autonomy-policy.md` for the tier model and `scripts/check-permissions.py` for the sync checker.

## 3.1 Permissions and local autonomy

Permissions are three-tier (see `.omni/autonomy-policy.md`): `allow` for reads/checks/tests/builds/project scripts/feature pushes/CI status, `ask` for consequential operations, `deny` for dangerous ones. The canonical bash map lives in `scripts/autonomy-map.json` and is mirrored in the agents.

Project-scoped paths and per-repo CI patterns are **generated** from `.omni/orchestrator.config.json`:

```bash
omni-refresh-permissions .            # writes/updates ./opencode.json
omni-refresh-permissions . --check    # report drift
```

The generator allows the project directory, every registered repo, the clone base path, the worktree root, and `/tmp/opencode` — no project or infrastructure names are hardcoded. Restart OpenCode after regenerating.

## 3.2 Project bootstrap (`omni-init`)

On a ready base VM, `omni-init` validates a project and scaffolds the registry, permissions, and project-local tiered agents. Prepare `.omni-local/env` and existing deploy keys under `.omni-local/ssh/` first (mode 700/600; never commit them). Dry-run is the default:

```bash
omni-init /path/to/project --answers answers.json --skip-vm --dry-run
omni-init /path/to/project --answers answers.json --skip-vm --apply
omni-set-tiers /path/to/project --check
```

`--apply` writes `.omni/project.yaml`, `.omni/orchestrator.config.json`, `.omni/tiers.json`, `opencode.json` permissions, and 42 project-local agents; the execution-ready document in `decision_logs/docs/execution/` must have no unresolved `Open Questions`. VM/container provisioning is not implemented yet: `--apply` without `--skip-vm` stops with a clear message. See `docs/omni-multi-project-operating-model.md`.

## 4. Optional Playwright MCP

Add this manually only when you want browser/UI validation:

```json
{
  "mcp": {
    "playwright": {
      "type": "local",
      "command": ["npx", "-y", "@playwright/mcp"],
      "enabled": true
    }
  }
}
```

## 5. Register product repositories (legacy `setup-omni` path)

For new multi-project setups, prefer `omni-init` (section 3.2). To register repositories manually, copy the example registry:

```text
.omni/orchestrator.config.example.json -> .omni/orchestrator.config.json
```

Then replace example values with real private GitHub SSH URLs and local paths.

The user must create those GitHub repositories manually before registration.

## 6. Restart OpenCode

OpenCode loads config, agents, and skills at startup. After changing `opencode.json`, `.opencode/agent/*.md`, or `.opencode/skills/**/SKILL.md`, quit and restart OpenCode.

## 7. Agent operating contract

All agents reference `.omni/agent-operating-contract.md`. Keep this file aligned with your desired safety, anti-hallucination, repository, and response-shape rules. If you change it, restart OpenCode so future sessions have the updated context available through the agent prompts and skills.
