# Manual OpenCode Setup

This project intentionally does not create or modify `opencode.json` automatically. Apply the configuration manually when you are ready.

## 1. Required environment variables

Set these outside the repo, for example in your shell profile, secret manager, or process environment:

```text
GITHUB_TOKEN
OPENCODE_ZEN_API_KEY
OPENCODE_API_KEY
```

Notes:

- `GITHUB_TOKEN` is used for GitHub API operations.
- SSH keys are still used for Git clone/fetch/push.
- `OPENCODE_ZEN_API_KEY` authenticates the `opencode` provider (OpenCode Zen: `opencode/deepseek-v4.1-flash` for T1-Doer/T2/T3, and the Seedream 5.5 image model).
- `OPENCODE_API_KEY` authenticates the `opencode-go` provider (OpenCode Go: `opencode-go/minimax-m4` for T1-Design, `opencode-go/glm-5.4` for T1-Critic).
- `XIAOMI_MIMO_API_KEY` (optional/manual) authenticates the `mimo` provider; MiMo is retained for optional/manual use only, not part of the active allocation.
- Do not commit real secret values.

## 2. Model IDs

Omni uses Chinese cloud models only — no Anthropic models, no local runtimes (vLLM/Ollama/llama.cpp), and no Zen `-free` tiers (daily usage limits; data may be used for model improvement).

The configured model IDs are:

```text
opencode/deepseek-v4.1-flash # T1-Doer, T2, T3 - OpenCode Zen, 1M/384K
opencode-go/minimax-m4       # T1-Design        - OpenCode Go, 1M/262K (UI/UX, multimodal)
opencode-go/glm-5.4          # T1-Critic        - OpenCode Go, 1M/131K (read-only advisory reviewer)
```

Every model ID must include its provider prefix (`opencode/...` or `opencode-go/...`). DeepSeek V4.1 Flash 1214 is Zen-only (`opencode/deepseek-v4.1-flash`); OpenCode Go is used only for `opencode-go/minimax-m4` and `opencode-go/glm-5.4`. Keep these IDs in sync across agent frontmatter, `.omni/model-allocation-policy.md`, `opencode.json`, and `.github/workflows/validate.yml`. If a configured model is unavailable, stop and ask; never substitute silently.

## 2.1 Model allocation

| Agent/work type | Model | Tier |
|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 |
| Strategy and definition | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Design and architecture | `opencode/deepseek-v4.1-flash` | T1-Doer |
| UI/UX design | `opencode-go/minimax-m4` | T1-Design |
| Legacy analysis | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Security analysis — primary (SAST/DAST, dependencies) | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Security analysis — second reviewer | `opencode-go/glm-5.4` | T1-Critic |
| PR validation — gate | `opencode/deepseek-v4.1-flash` | T1-Doer |
| PR validation — second reviewer | `opencode-go/glm-5.4` | T1-Critic |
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
solution-architect      -> opencode/deepseek-v4.1-flash
ui-ux-designer          -> opencode-go/minimax-m4
review-critic           -> opencode-go/glm-5.4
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
    "opencode-go": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "OpenCode Go",
      "options": {
        "baseURL": "https://opencode.ai/inference/go/openai/v1",
        "apiKey": "{env:OPENCODE_API_KEY}"
      },
      "models": {
        "minimax-m4": {
          "name": "MiniMax M4",
          "limit": { "context": 1048576, "output": 262144 },
          "modalities": { "input": ["text", "image", "video"], "output": ["text"] },
          "tool_call": true,
          "reasoning": true
        },
        "glm-5.4": {
          "name": "GLM-5.4",
          "limit": { "context": 1048576, "output": 131072 },
          "modalities": { "input": ["text", "image", "pdf"], "output": ["text"] },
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

## 5. Register product repositories

Copy the example registry:

```text
.omni/orchestrator.config.example.json -> .omni/orchestrator.config.json
```

Then replace example values with real private GitHub SSH URLs and local paths.

The user must create those GitHub repositories manually before registration.

## 6. Restart OpenCode

OpenCode loads config, agents, and skills at startup. After changing `opencode.json`, `.opencode/agent/*.md`, or `.opencode/skills/**/SKILL.md`, quit and restart OpenCode.

## 7. Agent operating contract

All agents reference `.omni/agent-operating-contract.md`. Keep this file aligned with your desired safety, anti-hallucination, repository, and response-shape rules. If you change it, restart OpenCode so future sessions have the updated context available through the agent prompts and skills.
