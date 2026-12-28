---
name: model-allocation
description: Use when deciding which Omni model tier applies to an agent or task — T1-Doer / T1-Design / T1-Critic thinkers, T2 builders, T3 operators — or when a configured model is unavailable.
---

# Model Allocation

Follow `.omni/model-allocation-policy.md`.

Key rules:

- Omni uses **Chinese cloud models only** — no Anthropic models, no local runtimes (vLLM/Ollama/llama.cpp).
- **Provider split:** DeepSeek V4.1 Flash 1214 is Zen-only (`opencode/deepseek-v4.1-flash`); `opencode-go/*` is used only for the T1-Design and T1-Critic specialists (`opencode-go/minimax-m4`, `opencode-go/glm-5.4`). Never route DeepSeek through `opencode-go`.
- **T1-Doer** (`opencode/deepseek-v4.1-flash`, 1M context / 384K output): primary autonomous thinker and gatekeeper — strategy, requirements, architecture, schema/API design, legacy analysis, primary security analysis, PR gate decision.
- **T1-Design** (`opencode-go/minimax-m4`, 1M context / 262K output): UI/UX design specialist (multimodal text/image/video).
- **T1-Critic** (`opencode-go/glm-5.4`, 1M context / 131K output): read-only advisory second reviewer for Security Analysis and PR Validation; never edits, never the gatekeeper — its findings are adjudicated by the T1-Doer gatekeeper.
- **T2 Builders** (`opencode/deepseek-v4.1-flash`, 1M context / 384K output): code/test/config generation, QA, DevOps, observability, documentation.
- **T3 Operators** (`opencode/deepseek-v4.1-flash`, 1M context / 384K output): orchestration routing, codebase search, traceability, GitHub API operations.
- A 1M-token context is a limit, not a license to load whole repositories. Summarize, chunk, and explore selectively.
- Prefer deterministic security scanners; LLMs assist triage and remediation only.
- If the configured model is unavailable, **ask the user instead of silently substituting**.
- Zen `-free` tiers are forbidden (daily usage limits, data used for improvement).
- Removed / not allowed: `kimi-code/k3.1-pro` (removed 2026-12-28 — too expensive; no escalation model), MiMo (`mimo/...`) optional/manual only, `opencode/deepseek-v4-flash` (retired 2026-10-05 → use `opencode/deepseek-v4.1-flash`), `glm-5.3*` (superseded by `opencode-go/glm-5.4`), `gemini-3-pro`, `kimi-k2.5`, `glm-5`, `minimax-m2.5`.
