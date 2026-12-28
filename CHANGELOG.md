# Changelog

All notable changes to Omni-Agent-Builder follow [SemVer](https://semver.org).
Entries cite PRs and ADRs where applicable.

## Unreleased

### Added
- **`review-critic` agent** (read-only advisory second reviewer, `opencode-go/glm-5.4`) for the G9 security and G10 PR gates; orchestrator delegation map, parallel groups, and `sdlc-handoffs` updated. Findings are adjudicated by the T1-Doer gatekeeper.

### Changed
- **Thinkers model stack (T1 split)**: `opencode/deepseek-v4.1-flash` (DeepSeek V4.1 Flash 1214) is the **T1-Doer** primary autonomous thinker and gatekeeper; `opencode-go/minimax-m4` (MiniMax M4) is the **T1-Design** UI/UX specialist; `opencode-go/glm-5.4` (GLM-5.4) is the **T1-Critic** read-only advisory second reviewer for security analysis and PR validation.
- **Kimi removed** from the config and policy (`kimi-code/k3.1-pro` and all Kimi references) — user decision (cost); there is no escalation model. MiMo remains optional/manual only; `glm-5.3*` superseded by `opencode-go/glm-5.4`.
- Agent frontmatter (13 T1-Doer agents → `opencode/deepseek-v4.1-flash`, `ui-ux-designer` → `opencode-go/minimax-m4`), CI allowed-model set, `opencode.json` provider config, `config/omni-providers.example.json`, project tiers (`t1_design`, `t1_critic`) and operator-script env defaults (`OPENCODE_API_KEY` replaces `KIMI_API_KEY`).

## v0.5.0 — 2026-12-28

Proxmox base-VM provisioning with one-command project deployment, Tailscale
auto-join, Kimi/DeepSeek model tiers, web image generation, and TypeScript
quality guidance.

### Added
- **Project-agnostic Proxmox base-VM provisioning** (PR #20): `scripts/omni-vm.py`
  (`validate` / `plan` / `apply` / `bootstrap`) creates and bootstraps a Debian 13
  cloud VM through the native Proxmox API; JSON schema and sanitized example
  (`config/omni-vm.schema.json`, `config/omni-vm.example.json`) keep the VM free
  of project names and secrets.
- **`scripts/omni-config.py`**: interactive generators for
  `~/.config/omni/omni-vm.json` and per-project configs (`init-vm`,
  `init-project <slug>`, `validate`); secrets are referenced by env-var name or
  0600 file only.
- **`scripts/omni-deploy.py`**: one-command end-to-end deploy — VM apply,
  `omni-sync-env.py push` (project secrets and SSH key pairs streamed over SSH
  stdin, values never printed), upload project config, `omni-project.py apply`.
- **`scripts/omni-project.py`**: project workspace/container runner on the VM —
  writes `.omni/{project.json,orchestrator.config.json,tiers.json,repo-registry.schema.json}`,
  generates the project `opencode.json` from the permissive sandbox profile,
  clones/verifies configured repositories, and starts an isolated per-project
  Docker container (`cap-drop ALL`, no Docker socket, memory/CPU/PID limits).
- **`scripts/omni-open.sh` / `scripts/opencode-wrapper.sh`**: environment-aware
  OpenCode launchers that load the nearest project `.omni-local/env` and use a
  standalone server.
- **`config/omni-providers.example.json` / `~/.config/omni/providers.json`**:
  single source for model providers (Kimi Code, MiMo, OpenCode Zen) — base URLs,
  models, context/output limits; the VM's global OpenCode config is generated
  from it.
- **Tailscale auto-join for VM bootstrap** (PR #21):
  `bootstrap.tailscale.auth_key_env`, `auth_key_file`, and `ssh` fields; the key
  is uploaded over SSH to a `600` temp file,
  `tailscale up --auth-key=file:<tmp> --ssh` joins the tailnet during bootstrap,
  and the temp file is removed after use (never in config, argv, or logs).
- **`typescript-quality` skill** (PR #19): strict TypeScript baseline, boundary
  parsing, sound state modeling, typed React/Vue components, and type-level
  tests, wired into frontend, test, and validator agents.
- **`web-image-generator` agent + `scripts/generate-web-image.py`** (PR #17):
  Seedream 5.5 website imagery via OpenCode Zen ($0.02 / 1K image, $0.035 / 2K).
- **Offline test suites** for VM config, project provisioning, env sync and VM
  scripts (`tests/test_omni_{config,project,sync_env,vm}.py`, 26 tests).
- **Docs**: `docs/proxmox-vm-provisioning.md`, operator config layout
  (`~/.config/omni/`), fish + bash installer parity (`install.fish`,
  `setup-omni-project.fish`).

### Changed
- **Model tiers**: T1 (14 agents) → `kimi-code/k3.1-pro` via the Kimi Code plan
  (1M context, no fallback); T2 (23 agents) and T3 (4 agents) →
  `opencode/deepseek-v4.1-flash` via OpenCode Zen (1M context / 384K output);
  default and `small_model` set accordingly; MiMo retained for optional/manual
  use only.
- **`kimi-code` provider config** (`KIMI_API_KEY`) and an orchestrator
  on-demand specialist entry for web imagery.
- **OpenCode V2 permissions** in the VM/project profiles and raised model
  context limits.
- **Roster**: 42 agents / 22 skills (added `web-image-generator` agent and
  `typescript-quality` skill).

### Fixed
- VM bootstrap hardening: wait for first-boot cloud-init/apt lock, install Docker
  CLI, kitty terminfo for tmux.
- `opencode` wrapper installed PATH-first at `~/.opencode/bin/opencode`; wrapper
  loads the project env for Zen models.
- Reset stale VM SSH host key on recreate; HTTPS `GITHUB_TOKEN` fallback for repo
  clones when no usable SSH key.
- OpenCode 2.x Zen key alias (`OPENCODE_API_KEY` ↔ `OPENCODE_ZEN_API_KEY`).
- SSH failure reporting shows the tail of the bootstrap output instead of the
  head.

### Notes
- Verified by CI `omni-validate` (JSON, agent/skill structure, permission map,
  secret scan) and 26 offline unit tests; the end-to-end `omni-deploy.py` flow
  (VM + secrets/SSH sync + project workspace/container + Tailscale join) was
  exercised on Proxmox.
- The optional `local_env`/local-VM workflow was not exercised for this release.
- Rollback: previous release tag `v0.4.0` (`ec65424`).

## v0.4.0 — 2026-11-27

Local-first delivery workflow, project-scoped autonomy, and an orchestrator
routing test suite.

### Added
- **Local-first candidate workflow** (PR #13): candidate branches are verified
  against a per-iteration local test database (project-defined `local_env`), a
  per-delivery manual test document gates the merge to `develop`, and the local
  dev database is synced after merges.
- **`local-env-engineer` agent** (roster 40 → 41): environment up/down,
  per-iteration test DBs, migrations, health/ledger verification, and
  post-merge dev-DB sync via the project's own scripts.
- **`local-environment` and `manual-test-plan` skills**: engine/runtime-agnostic
  lifecycle, iteration loop, and approval gate; `qa-validator` owns the manual
  test document.
- **Registry schema**: optional `local_env` and `worktrees` blocks, plus
  `local_env.cwd` for scripts in nested repos.
- **Project-scoped development autonomy** (PR #13): canonical 151-rule
  dev-autonomy map (`scripts/autonomy-map.json`) mirrored in the orchestrator
  and 21 dev-loop agents; `scripts/omni-refresh-permissions.py` generates
  project path and per-repo CI permissions from the registry — idempotent,
  with `--check`, and no project or infra names hardcoded.
- **Orchestrator routing suite** (PR #14):
  `scripts/test-orchestrator-routing.sh` — 44 behavioral checks (36
  single-agent, 4 no-over-delegation, 4 multi-agent plans) with `--suite`,
  `--model`, `--timeout`, and `--keep`; supports re-testing after a model
  change.

### Changed
- **Autonomy policy**: development proceeds autonomously (local env, test DB,
  tests, fix loop) and stops only on a problem decision, a blocked action, or a
  human-only action. Release and deploy commands remain the user's.
- **Setup/install**: `setup-omni-project.{sh,fish}` and `install.{sh,fish}`
  invoke the permission generator; project permissions are regenerated from the
  registry.
- **Docs**: README, manual setup, blueprint, vocabulary, and the agent/skill
  audit updated for 41 agents / 21 skills and the local-first workflow.

### Fixed
- `local_env.cwd` is optional, so scripts can live in nested repos
  (`e07bfb2`).

### Notes
- Configuration, scripts, and docs only; no product-repo breaking changes.
  Existing registries remain valid — the new blocks are optional.
- Adopt via `install.sh` / `setup-omni-project` or re-run
  `omni-refresh-permissions` for project-scoped permissions.

## v0.3.0 — 2026-11-02

Infrastructure agent, parallel execution, and decision autonomy.

### Added
- **`infra-engineer` agent** (roster 39 → 40): provisions VMs, networking,
  k3s and deployment plumbing on a homelab or cloud providers
  (OpenTofu/Terraform + Ansible + cloud-init) with plan-first,
  approval-gated, secret-free rules and a capability preflight. Invoked on
  demand — no SDLC gate. Provider support matrix documented (Proxmox
  primary; AWS/GCP/Azure validated per provider; Hetzner/DigitalOcean
  best-effort).
- **Parallel agent execution**: the orchestrator spawns independent agents
  concurrently (parallel groups per gate, ≤5 at a time, one-writer-per-repo
  rules, batched questions), documented in the orchestrator prompt and
  `sdlc-handoffs`.
- **Decision autonomy**: decide/ask/never matrix in `.omni/autonomy-policy.md`
  — reversible choices proceed with logging (ADR + activity journal); an
  assumption budget of 3 per feature; only blocking gaps are asked.
- **Stack auto mode**: `stack_selection_mode: auto_from_registry` uses the
  product's approved `stack` block (no prompt, ADR recorded); schema-enforced
  and documented in README.

### Changed
- Builders run stages autonomously with per-stage reports; research is
  autonomous; dependency approval is limited to new frameworks/services/
  runtimes (existing deps and version bumps proceed).
- `solution-architect` Phase 0 splits blocking vs non-blocking questions
  (final blueprint approval retained).
- `requirements-writer`: non-blocking gaps become documented assumptions.

### Fixed
- Quoted two agent descriptions containing colons (strict-YAML safe).

### Repository
- Repo-sync guard: `AGENTS.md`, `.githooks/pre-commit`, `.githooks/pre-push`,
  `.omni/repo-sync-policy.md` — enforces the worktree → PR flow.

## v0.2.0 — 2026-10-18

Portability cleanup and orchestrator autonomy.

### Added
- **Orchestrator autonomy** — three-tier bash permission model
  (`allow`/`ask`/`deny`) per `.omni/autonomy-policy.md`: safe checks, git
  reads, commits and feature-branch pushes run silently; consequential
  commands stop for approval; dangerous commands (force-push, `rm -rf`,
  repo create/delete, sudo…) are blocked. Verified against OpenCode's own
  resolver in both repo and global-only environments.
- **Activity journal** — append-only
  `decision_logs/docs/traceability/activity-log.md` records every
  autonomous work session (format defined in the autonomy policy); the
  logging duty is part of the operating contract. ADR requirements
  unchanged and never waived by autonomy.
- `scripts/check-permissions.py` — validates the 101-rule permission map
  and its mirrors (32-command resolution matrix); runs in CI.

### Changed
- **All personal path references removed** (issue #5): docs, templates,
  and configs now use a neutral, user-choosable clone base directory;
  `setup-omni` scripts (bash + fish) require an explicit base path
  (no default) and explain that any directory can be chosen.
- CI: `actions/checkout` bumped 4 → 7 (Dependabot, PR #6).
- Permission docs corrected to "last matching rule wins" semantics
  (README, manual, vocabulary).

### Notes
- No breaking changes for product repos: the clone base path is read from
  `.omni/orchestrator.config.json`; existing registered configs keep
  working.

## v0.1.1 — 2026-10-05

Model-allocation fix and repository hardening.

### Fixed
- **DeepSeek V4 Flash is deprecated/retired** — all T3 Operator traffic
  (`omni-orchestrator`, `codebase-explorer`, `traceability-keeper`,
  `github-operator`, and `small_model`) now routes to
  `opencode/deepseek-v4.1-flash`. New users hitting the dead endpoint no
  longer waste time debugging. Closes #3.
- `omni-validate` CI allowlist updated to the new model ID (the workflow
  gate initially rejected the correctly-swapped agents).

### Security
- Exposure/secret audit across tracked files, full git history, and
  configs: zero secret values found. GitHub secret scanning + push
  protection + Dependabot security updates enabled.
- Branch protection on `main`/`develop`: PRs required, CODEOWNERS review,
  `omni-validate` required check; force-push and branch deletion blocked;
  private vulnerability reporting enabled.
- Personal email addresses scrubbed from all commit metadata
  (GitHub noreply now, attribution preserved) and from commit
  messages/file content (redaction labels). Pre-rewrite history kept in a
  private notes repository.
- Internal design transcript (`all-history-conversation.md`) erased from
  history; preserved in the private notes repository.

## v0.1.0 — 2026-09-28

First public release of the Omni agent system.

### Agent system

- **39 specialized agents** across strategy, design, implementation
  (Rust/Python/C#/Vue/React), legacy reverse-engineering, security, QA,
  DevOps, observability, governance, and GitHub/PR operations.
- **19 reusable skills**: SDLC handoffs with phase gates G1–G12, ID
  traceability (BC/UC/REQ/NFR/AC/TC/DEF/ADR), requirements quality
  (Gherkin ACs + NFR taxonomy), security review (severity taxonomy +
  findings table), test strategy, API design, data modeling,
  observability standards, CI/CD & release, docs structure, UI/UX
  standards (WCAG 2.2 AA), stack selection, ADR writing, GitHub
  workflow, dependency selection, legacy analysis, PR validation,
  model allocation, operating contract.
- **7 policies** under `.omni/` + shared anti-hallucination operating
  contract.
- **6 commands**: `omni-onboard-product`, `omni-new-feature`,
  `omni-as-is`, `omni-pr-review`, `omni-release`,
  `omni-update-traceability`.

### Model allocation (ADR in commit `b8ac9c7`)

- Three Chinese cloud tiers: T1 Thinkers `mimo/mimo-v2.6-pro`,
  T2 Builders `mimo/mimo-v2.6-flash`, T3 Operators
  `opencode/deepseek-v4-flash` (all 1M-token context).
- Anthropic models, local runtimes, deprecated Zen models, and Zen
  free tiers excluded by decision.

### Workflow & governance

- Branch model `feature/* → develop → release/* → main`; merge commits
  only (squash/rebase forbidden).
- Bounded PR validation loop (max 3 fix loops, then human escalation).
- Decision-log/ADR discipline; RTM traceability matrix.

### Tooling

- Global installer + interactive project setup scripts for bash and
  fish (`scripts/install.sh`, `setup-omni-project.sh`, `.fish`
  variants).
- `apply-repo-security.sh`: branch protection + repo hardening for
  public use.
- CI validation workflow: JSON validity, agent structure, skill
  frontmatter, secret-pattern scan.
- Security intake: `SECURITY.md`, private vulnerability reporting,
  CODEOWNERS, structured issue/PR templates, Dependabot.

### Docs

- `docs/vocabulary.md` (shared jargon glossary).
- `docs/agent-skill-audit-2026-09-28.md` (full audit tracking).
- Refreshed `README.md`, `blueprint.md`, `manual-opencode-setup.md`.
