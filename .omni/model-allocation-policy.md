# Model Allocation Policy

Omni runs entirely on **Chinese cloud models** — Anthropic models and local runtimes (vLLM, Ollama, llama.cpp) are excluded by decision. The current allocation uses **OpenCode** (Zen + Go) for all tiers: **OpenCode Zen** for T1-Doer/T2/T3 and the image model, **OpenCode Go** for the T1-Design and T1-Critic specialists. Other configured providers remain installed but are not part of the active allocation.

| Provider | Auth env | Endpoint | Models used |
|---|---|---|---|
| `opencode` (OpenCode Zen) | `OPENCODE_ZEN_API_KEY` | `https://opencode.ai/zen/v1` | `opencode/deepseek-v4.1-flash` (T1-Doer, T2, T3); image model `seedream-5.5` via the Zen image API |
| `opencode-go` (OpenCode Go) | `OPENCODE_API_KEY` | `https://opencode.ai/inference/go/openai/v1` | `opencode-go/minimax-m4` (T1-Design); `opencode-go/glm-5.4` (T1-Critic) |

**Provider split:** DeepSeek V4.1 Flash 1214 is served **only by OpenCode Zen** (`opencode/deepseek-v4.1-flash`) — never via `opencode-go`. OpenCode Go is used **only** for the two specialists (`opencode-go/minimax-m4`, `opencode-go/glm-5.4`).

## Model Tiers

The T1 Thinkers tier is split into three specialist roles; T2 and T3 are unchanged.

| Tier | Model | Role | Context | Selection rule |
|---|---|---|---|---|
| **T1-Doer** (Thinkers — primary) | `opencode/deepseek-v4.1-flash` (DeepSeek V4.1 Flash 1214) | Primary autonomous thinker and gatekeeper | 1M / 384K output | Strategy, requirements, architecture, schema/API design, legacy analysis, primary security analysis, PR gate decision — the single decision-maker for grades |
| **T1-Design** (Thinkers — design specialist) | `opencode-go/minimax-m4` (MiniMax M4) | UI/UX design specialist | 1M / 262K output | UI/UX design synthesis; multimodal input (text/image/video). Deliverable hardening (tokens JSON, WCAG checklist, state matrix) is normalized by T1-Doer |
| **T1-Critic** (Thinkers — cautious reviewer) | `opencode-go/glm-5.4` (GLM-5.4) | Read-only second reviewer | 1M / 131K output | Advisory high-recall second review for security analysis and PR validation only; never edits, never the gatekeeper |
| **T2 Builders** | `opencode/deepseek-v4.1-flash` | Builders | 1M / 384K output | Agents that generate code, tests, or configs at volume or iterate with tools |
| **T3 Operators** | `opencode/deepseek-v4.1-flash` | Operators | 1M / 384K output | Routing, API calls, classification, tracking, search — fast and cheap |

No fallback models: each tier role is assigned exactly one model. If the provider is unavailable or the quota is exhausted, stop and report; do not silently substitute another model.

A 1M-token context window is still a limit, not permission to load entire large repositories blindly. Agents must summarize, chunk, and inspect selectively when repositories exceed what is needed for the task.

## Concrete Allocation Plan

| Agent type | Model | Tier | Reasoning |
|---|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 | High-frequency routing; cheap and fast |
| Strategy and definition | `opencode/deepseek-v4.1-flash` | T1-Doer | Strongest safe default for autonomous long-horizon reasoning |
| Design and architecture | `opencode/deepseek-v4.1-flash` | T1-Doer | Top autonomous agentic reasoning for architecture, schema, and API design |
| UI/UX design | `opencode-go/minimax-m4` | T1-Design | Multimodal design specialist (text/image/video); best design quality in the stack |
| Legacy analysis | `opencode/deepseek-v4.1-flash` | T1-Doer | Long-horizon repository reasoning |
| Security analysis — primary | `opencode/deepseek-v4.1-flash` | T1-Doer | Strong security reasoning and reliable autonomous delivery; deterministic scanners still run first |
| Security analysis — second reviewer | `opencode-go/glm-5.4` | T1-Critic | Read-only, high-recall second pass (advisory findings only) |
| PR validation — gate | `opencode/deepseek-v4.1-flash` | T1-Doer | Single gatekeeper for `approve`/`needs-work` decisions |
| PR validation — second reviewer | `opencode-go/glm-5.4` | T1-Critic | Read-only advisory review complementing the gate |
| Backend/frontend code generation | `opencode/deepseek-v4.1-flash` | T2 | High-volume code output with agentic tool use |
| Unit test generation | `opencode/deepseek-v4.1-flash` | T2 | Same builder profile as implementation |
| QA and performance testing | `opencode/deepseek-v4.1-flash` | T2 | Test generation and validation |
| DevOps and release | `opencode/deepseek-v4.1-flash` | T2 | Pipeline and rollback configurations |
| Observability | `opencode/deepseek-v4.1-flash` | T2 | Logging/monitoring strategy close to implementation |
| Documentation | `opencode/deepseek-v4.1-flash` | T2 | Documentation synthesis |
| Web image generation | `opencode/deepseek-v4.1-flash` + `seedream-5.5` | T2 + image | `web-image-generator`; Seedream images at $0.02/1K, $0.035/2K |
| Codebase search / explorer | `opencode/deepseek-v4.1-flash` | T3 | Fast, low-cost classification and search |
| Traceability governance | `opencode/deepseek-v4.1-flash` | T3 | Fast updates for RTM tracking |
| GitHub operations | `opencode/deepseek-v4.1-flash` | T3 | GitHub API operations |

## Agent Model Defaults

### T1-Doer — `opencode/deepseek-v4.1-flash`

- `business-interpreter`
- `use-case-modeler`
- `requirements-writer`
- `solution-architect`
- `data-schema-modeler`
- `api-contract-designer`
- `legacy-python-analyst`
- `legacy-csharp-analyst`
- `sast-scanner`
- `dast-tester`
- `dependency-auditor`
- `pr-validator`
- `privacy-compliance-reviewer`

### T1-Design — `opencode-go/minimax-m4`

- `ui-ux-designer`

### T1-Critic — `opencode-go/glm-5.4`

- `review-critic`

### T2 Builders — `opencode/deepseek-v4.1-flash`

- `prioritization-agent`
- `frontend-vue-engineer`
- `frontend-react-engineer`
- `backend-rust-engineer`
- `backend-python-engineer`
- `backend-csharp-engineer`
- `unit-test-generator`
- `schema-extractor`
- `integration-tester`
- `e2e-test-engineer`
- `load-simulator`
- `qa-validator`
- `uat-mimic`
- `accessibility-auditor`
- `pipeline-engineer`
- `infra-engineer`
- `local-env-engineer`
- `rollback-manager`
- `release-manager`
- `data-migration-engineer`
- `logging-strategist`
- `alerting-monitor`
- `technical-writer`
- `web-image-generator`

### T3 Operators — `opencode/deepseek-v4.1-flash`

- `omni-orchestrator`
- `codebase-explorer`
- `traceability-keeper`
- `github-operator`

### OpenCode defaults

- `model`: `opencode/deepseek-v4.1-flash`
- `small_model`: `opencode/deepseek-v4.1-flash`

### Project tiers (`~/.config/omni/projects/<slug>.json` `.tiers`)

- `t1` — T1-Doer (`opencode/deepseek-v4.1-flash`)
- `t1_design` — T1-Design (`opencode-go/minimax-m4`)
- `t1_critic` — T1-Critic (`opencode-go/glm-5.4`)
- `t2` — T2 Builders (`opencode/deepseek-v4.1-flash`)
- `t3` — T3 Operators (`opencode/deepseek-v4.1-flash`)

## Rules

- Every model ID must include its provider prefix (`opencode/...` or `opencode-go/...`).
- **Provider split:** `opencode/deepseek-v4.1-flash` is Zen-only (DeepSeek V4.1 Flash 1214). `opencode-go/*` is reserved for `opencode-go/minimax-m4` (T1-Design) and `opencode-go/glm-5.4` (T1-Critic) — never route DeepSeek through `opencode-go`.
- No fallback models: if a configured tier model is unavailable or quota-exhausted, **stop and report** — never substitute silently.
- The **T1-Critic** (`opencode-go/glm-5.4`) is **read-only and advisory**: it produces findings only. The T1-Doer gatekeeper (`sast-scanner` for G9, `pr-validator` for G10) adjudicates each finding (confirm or dismiss with evidence) and decides `approve`/`needs-work`. Never give the Critic write access or long autonomous tool loops; any Critical/High finding from the Critic must be adjudicated before the gate closes.
- Prefer deterministic security scanners (SAST/DAST tooling) over LLM judgment; the LLMs assist triage and remediation guidance only.
- Keep model IDs in sync across: agent frontmatter, this policy, `opencode.json`, `manual-opencode-setup.md`, and `.github/workflows/validate.yml` (`ALLOWED` set).

## Do Not Use

| Model / class | Reason |
|---|---|
| Any `claude-*` | Excluded by decision |
| Local runtimes (`vllm/`, `ollama/`, `llama.cpp`) | Excluded by decision |
| `kimi-code/k3.1-pro` (and all `kimi-code/*`, `opencode-go/kimi-*`, `opencode/kimi-*`) | **Removed 2026-12-28 (user decision)** — too expensive ($2/$10 per 1M tokens). Not an escalation model; removed from config. |
| `mimo/...` (MiMo V2.6 Pro/Flash) | Retired from the thinkers stack; optional/manual use only, not part of the active allocation |
| `opencode/deepseek-v4-flash` | **Retired 2026-10-05 (user decision)** — all traffic uses `opencode/deepseek-v4.1-flash` |
| `opencode-go/deepseek-v4.1-flash` | **Not allowed** — DeepSeek V4.1 Flash 1214 is Zen-only (`opencode/deepseek-v4.1-flash`); OpenCode Go is reserved for T1-Design/T1-Critic |
| `opencode/glm-5.3*`, `opencode-go/glm-5.3*` | Superseded by `opencode-go/glm-5.4` (T1-Critic) |
| `opencode/gemini-3-pro` | **Deprecated** on OpenCode Zen (2026-03-09) |
| `opencode/kimi-k2.5`, `opencode/glm-5`, `opencode/minimax-m2.5` | Deprecated on OpenCode Zen |
| Zen `-free` tiers (`deepseek-v4-flash-free`, `mimo-v2.6-flash-free`, …) | Hard daily usage limits, "limited time" availability, data may be used for model improvement |

## No escalation model

There is no paid escalation model. `kimi-code/k3.1-pro` was removed by user decision (2026-12-28, cost). If a task cannot be completed with the configured model, stop and report to the user; do not substitute another model.

## Image generation

`seedream-5.5` is a non-text OpenCode Zen image model used by `web-image-generator`; it is not assignable as an agent `model:`. Zen list prices: **$0.02 / 1K image**, **$0.035 / 2K**. It is called by `scripts/generate-web-image.py` (or OpenCode's `generate_image` tool) with the existing `OPENCODE_ZEN_API_KEY`.
