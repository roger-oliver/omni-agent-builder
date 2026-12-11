# Model Allocation Policy

Omni runs entirely on **Chinese cloud models** — Anthropic models and local runtimes (vLLM, Ollama, llama.cpp) are excluded by decision. The current allocation uses **Kimi Code** for T1 and **OpenCode Zen** for T2/T3. Other configured providers remain installed but are not part of the active T1/T2/T3 allocation.

| Provider | Auth env | Endpoint | Models used |
|---|---|---|---|
| `kimi-code` (Kimi Code plan) | `KIMI_API_KEY` | `https://api.kimi.ai/coding/v1` | `kimi-code/k3.1-pro` |
| `opencode` (OpenCode Zen) | `OPENCODE_ZEN_API_KEY` | `https://opencode.ai/zen/v1` | `opencode/deepseek-v4.1-flash`; image model `seedream-5.5` via the Zen image API |

## Model Tiers

| Tier | Model | Cost | Context | Selection rule |
|---|---|---|---|---|
| **T1 Thinkers** | `kimi-code/k3.1-pro` | Kimi Code subscription (1M context on Pro) | 1M tokens | Agents that "think on a solution": architecture, schema/API design, strategy, requirements, legacy reverse-engineering, security analysis, visual design, PR gate |
| **T2 Builders** | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M in/out (Zen list) | 1M / 384K output | Agents that generate code, tests, or configs at volume or iterate with tools |
| **T3 Operators** | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M in/out (Zen list) | 1M / 384K output | Routing, API calls, classification, tracking, search — fast and cheap |

No fallback models: each tier is assigned exactly one model. If the provider is unavailable or the Kimi quota is exhausted, stop and report; do not silently substitute another model.

A 1M-token context window is still a limit, not permission to load entire large repositories blindly. Agents must summarize, chunk, and inspect selectively when repositories exceed what is needed for the task.

## Concrete Allocation Plan

| Agent type | Model | Tier | Reasoning |
|---|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 | High-frequency routing; cheap and fast |
| Strategy and definition | `kimi-code/k3.1-pro` | T1 | Complex reasoning for business analysis and requirements |
| Design and architecture | `kimi-code/k3.1-pro` | T1 | Top-tier reasoning for schema and API design |
| UI/UX design | `kimi-code/k3.1-pro` | T1 | Multimodal input (text/image/video); strong visual-coding scores |
| Legacy analysis | `kimi-code/k3.1-pro` | T1 | Complex reasoning for legacy codebase analysis |
| Security scanning | `kimi-code/k3.1-pro` | T1 | Deep analysis for threats and vulnerabilities |
| PR validation | `kimi-code/k3.1-pro` | T1 | Quality gate — consequential judgment |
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

### T1 Thinkers — `kimi-code/k3.1-pro`

- `business-interpreter`
- `use-case-modeler`
- `requirements-writer`
- `solution-architect`
- `data-schema-modeler`
- `api-contract-designer`
- `ui-ux-designer`
- `legacy-python-analyst`
- `legacy-csharp-analyst`
- `sast-scanner`
- `dast-tester`
- `dependency-auditor`
- `pr-validator`
- `privacy-compliance-reviewer`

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

## Rules

- Every model ID must include its provider prefix (`kimi-code/...` or `opencode/...`).
- No fallback models: if a configured tier model is unavailable or quota-exhausted, **stop and report** — never substitute silently.
- Prefer deterministic security scanners (SAST/DAST tooling) over LLM judgment; the LLM assists triage and remediation guidance only.
- Keep model IDs in sync across: agent frontmatter, this policy, `opencode.json`, and `manual-opencode-setup.md`.

## Do Not Use

| Model / class | Reason |
|---|---|
| Any `claude-*` | Excluded by decision |
| Local runtimes (`vllm/`, `ollama/`, `llama.cpp`) | Excluded by decision |
| `opencode/deepseek-v4-flash` | **Retired 2026-10-05 (user decision)** — all T3 traffic redirects to `opencode/deepseek-v4.1-flash` |
| `opencode/gemini-3-pro` | **Deprecated** on OpenCode Zen (2026-03-09) |
| `opencode/kimi-k2.5`, `opencode/glm-5`, `opencode/minimax-m2.5` | Deprecated on OpenCode Zen |
| Zen `-free` tiers (`deepseek-v4-flash-free`, `mimo-v2.6-flash-free`, …) | Hard daily usage limits, "limited time" availability, data may be used for model improvement |

MiMo models (`mimo/...`) remain configured for optional/manual use only; they are not part of the current T1/T2/T3 allocation.

## Image generation

`seedream-5.5` is a non-text OpenCode Zen image model used by `web-image-generator`; it is not assignable as an agent `model:`. Zen list prices: **$0.02 / 1K image**, **$0.035 / 2K**. It is called by `scripts/generate-web-image.py` (or OpenCode's `generate_image` tool) with the existing `OPENCODE_ZEN_API_KEY`.

## Optional experiment

Kimi K3.1 Pro HighSpeed and K2.7 Code HighSpeed are latency variants of the Kimi plan; they consume roughly 2× quota. Not adopted by default; A/B only when latency is the bottleneck.
