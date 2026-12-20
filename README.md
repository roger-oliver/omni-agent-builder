# Omni-Agent-Builder

**An OpenCode-based software factory: 42 specialized AI agents, 21 reusable skills, and enforceable SDLC policies that orchestrate the full product lifecycle — business context, requirements, architecture, data/API design, UI/UX, implementation (Rust/Python/C#/Vue/React), testing, security, observability, releases, and legacy reverse-engineering — across user-registered GitHub repositories, with human-approval gates and decision-log discipline built in.**

Omni-Agent-Builder is a meta-project: it configures the agent system only. It must not contain generated product frontend code, backend code, UI assets, legacy source code, or product decision logs. Product work happens in separate private GitHub repositories created by the user and registered with the orchestrator.

## Current Status

Implemented in this repo:

- Final blueprint: `blueprint.md`
- Manual OpenCode setup guide: `manual-opencode-setup.md`
- `opencode.json`: root OpenCode configuration (default agent, providers, permissions, skills)
- `.omni/orchestrator.config.json`: active repo registry for product repositories
- `.omni/orchestrator.config.example.json`: example/template repo registry
- `.omni/repo-registry.schema.json`: JSON schema for validating the registry
- Omni policies under `.omni/` (autonomy, stack, dependency, GitHub, decision-log, model-allocation, legacy-analysis)
- Shared anti-hallucination and operating contract: `.omni/agent-operating-contract.md`
- 42 OpenCode agent prompt files under `.opencode/agent/`
- 21 reusable OpenCode skills under `.opencode/skills/`
- Global setup scripts under `scripts/` (installer + interactive project setup for bash and fish)
- `docs/vocabulary.md` (shared jargon glossary) and `docs/agent-skill-audit-2026-09-28.md` (revision tracking)

## Installation

Clone this repository and run the installer once per machine. It installs the
project-setup scripts globally so `setup-omni` (bash) and `setup-omni.fish`
work from any directory:

```bash
# Bash/Zsh — clone to any directory you like; the path below is just an example
git clone <repo-url> ~/omni-agent-builder
cd ~/omni-agent-builder
./scripts/install.sh

# Fish — same, the path is an example
git clone <repo-url> ~/omni-agent-builder
cd ~/omni-agent-builder
./scripts/install.fish
```

What the installer does:

| Step | Target |
|------|--------|
| Copy setup scripts | `~/.config/opencode/setup-omni-project.{sh,fish}` |
| Copy bootstrap scripts | `~/.config/opencode/omni-init.py`, `omni-set-tiers.py`, `omni-tier-agents.json` |
| Copy permission tooling | `~/.config/opencode/omni-refresh-permissions.py`, `autonomy-map.json` |
| Copy registry schema | `~/.config/opencode/instructions/repo-registry.schema.json` (only if missing) |
| Create PATH links | `~/.local/bin/setup-omni` → bash script |
| | `~/.local/bin/setup-omni.fish` → fish script |
| | `~/.local/bin/omni-init` → `omni-init.py` |
| | `~/.local/bin/omni-set-tiers` → `omni-set-tiers.py` |
| Check PATH | warns if `~/.local/bin` is not on `PATH` |

Then create any new project:

```bash
mkdir my-project && cd my-project
setup-omni            # bash/zsh
setup-omni.fish       # fish
```

The setup script asks for the project name, GitHub org (placeholder allowed),
a **required** base clone path (any directory you choose — no default), and
which repos to register, then generates the minimal Omni
structure:

```text
my-project/
├── opencode.json
└── .omni/
    ├── orchestrator.config.json
    └── repo-registry.schema.json
```

### Project bootstrap (`omni-init`) — multi-project operating model

The newer bootstrap path is documented in
[`docs/omni-multi-project-operating-model.md`](docs/omni-multi-project-operating-model.md).
It bootstraps a project directory containing `decision_logs/`, `backend/`,
`frontend/`, `ui_ux/`, `.omni/`, `.omni-local/` (operator secrets, mode 700,
untracked), `.opencode/agent/` (project-local tiered agents), and `.worktrees/`.

Prepare `.omni-local/env` (key names; never commit) and existing SSH key pairs
under `.omni-local/ssh/` first. `omni-init` **never generates keys** and never
writes secret values to the project.

```bash
# Dry-run first (default): validates answers, secrets, ports, and execution doc
omni-init /path/to/project --answers answers.json --skip-vm --skip-repos --skip-ports

# Apply on a ready base VM (first slice; VM creation provider is not implemented yet)
omni-init /path/to/project --answers answers.json --skip-vm --apply

# Refresh/verify only the project-local agents and T1/T2/T3 model assignments
omni-set-tiers /path/to/project --check
```

`omni-init --apply` scaffolds `.omni/project.yaml`, `.omni/tiers.json`,
`.omni/orchestrator.config.json`, `opencode.json` permissions, and 42
project-local agent files. The execution-ready document
(`decision_logs/docs/execution/<feature>.md`) must have no unresolved
`Open Questions` before the owner says `go`. Without `--skip-vm`, `--apply`
currently stops with "VM creation provider is not implemented yet"; use
`--skip-vm` on a ready base VM until that slice lands.

## Design Principles

- OpenCode-native first: use agents, skills, permissions, commands, providers, and MCP before custom plugins.
- Repositories are user-created only; agents must never create GitHub repositories.
- Registered product repos are cloned under the clone base path you choose (configured in `.omni/orchestrator.config.json`).
- GitHub API operations use `GITHUB_TOKEN` only.
- SSH keys are used for Git clone/fetch/push.
- Secrets must be environment variables and must never be committed.
- Stack selection follows `stack-policy`: ask by default, or use the product's approved stack when `stack_selection_mode: auto_from_registry`.
- Agents run in parallel when independent: fan-out gates are parallelized and user questions are batched.
- Local-first delivery: candidate branches are verified locally (environment up, per-iteration test database migrated, automated tests green) before review.
- The user's manual-test approval gates the merge to `develop`; release and deploy commands stay with the user.
- Development runs autonomously (build/migrate/test/fix) and stops only on a problem decision, a blocked action, or a human-only action.
- Engineering agents are language-specialized but not framework-locked.
- Passing PRs may auto-merge into `develop`.
- Merge to `main`, production deployment, rollback execution, repo creation, repo deletion, and force-push remain human-approved.

## Repository Layout

```text
.
├── README.md
├── opencode.json                  # Root OpenCode configuration
├── blueprint.md
├── initial-blueprint.md
├── manual-opencode-setup.md
├── scripts/
│   ├── install.sh                     # Global installer (bash)
│   ├── install.fish                   # Global installer (fish)
│   ├── setup-omni-project.sh          # Interactive project setup (bash)
│   ├── setup-omni-project.fish        # Interactive project setup (fish)
│   ├── apply-repo-security.sh         # Branch protection + repo hardening
│   ├── check-permissions.py           # Permission map validator (CI)
│   ├── autonomy-map.json              # Canonical development-autonomy bash map
│   ├── omni-refresh-permissions.py    # Generates project-scoped permissions
│   ├── omni-init.py                   # Project bootstrap/validation CLI
│   ├── omni-set-tiers.py              # Copies project agents; applies tier models
│   └── omni-tier-agents.json          # T1/T2/T3/image agent manifest
├── tests/                             # unittest coverage for bootstrap scripts
├── SECURITY.md                        # Vulnerability reporting + contribution rules
├── .github/
│   ├── workflows/validate.yml         # PR CI gate (structure + secret scan)
│   ├── dependabot.yml                 # Actions updates
│   ├── CODEOWNERS                     # @roger-oliver reviews everything
│   ├── pull_request_template.md
│   ├── CODE_OF_CONDUCT.md
│   └── ISSUE_TEMPLATE/                # Bug/feature forms; blank issues disabled
├── docs/
│   ├── vocabulary.md                  # Shared jargon glossary
│   └── agent-skill-audit-2026-09-28.md  # Agent/skill revision tracking
├── .omni/
│   ├── orchestrator.config.json          # Active repo registry
│   ├── orchestrator.config.example.json  # Example/template repo registry
│   ├── repo-registry.schema.json
│   ├── agent-operating-contract.md
│   ├── autonomy-policy.md
│   ├── model-allocation-policy.md
│   ├── stack-policy.md
│   ├── dependency-selection-policy.md
│   ├── github-policy.md
│   ├── decision-log-policy.md
│   └── legacy-analysis-policy.md
└── .opencode/
    ├── agent/
    │   └── 42 agent prompt files
    └── skills/
        └── 21 reusable skill folders
```

## Important Files

### `opencode.json`

Root OpenCode configuration. Sets the default agent to `omni-orchestrator`, configures providers (Xiaomi MiMo, OpenCode Zen), loads skills from `.opencode/skills`, and defines security permissions (deny force-push, repo creation, `rm -rf`; allow read/glob/grep; ask for edit/bash/webfetch).

### `blueprint.md`

The authoritative project blueprint. It describes the purpose, repository model, security policy, OpenCode strategy, agent roster, GitHub workflow, PR validation loop, decision logging, dependency policy, legacy analysis policy, and implementation roadmap.

### `manual-opencode-setup.md`

Manual setup instructions for OpenCode. This includes provider configuration for Xiaomi MiMo and OpenCode Zen, permissions, and skill loading guidance.

### `.omni/orchestrator.config.example.json`

Example Omni repo registry. Copy it to `.omni/orchestrator.config.json` when onboarding real product repositories, then replace example values with real private GitHub SSH URLs and local paths.

### `.omni/orchestrator.config.json`

Active repo registry. The orchestrator reads this at runtime to know which product repos exist, their SSH URLs, local paths, branch strategy, and GitHub settings. Update this file with real values before starting product work.

### `.omni/repo-registry.schema.json`

JSON schema for validating the Omni repo registry.

### `.omni/agent-operating-contract.md`

Shared non-negotiable behavior contract for all agents. It defines source-of-truth hierarchy, anti-hallucination rules, required response shape, safety rules, repository checklist, and artifact quality bar.

### `.omni/model-allocation-policy.md`

Three-tier model routing over Chinese cloud models only (no Anthropic, no local runtimes). `kimi-code/k3.1-pro` for deep-reasoning agents (Kimi Code plan), `opencode/deepseek-v4.1-flash` for code/test generation and routing — the latter with 1M context / 384K output.

### `.opencode/agent/`

Contains one Markdown file per OpenCode agent.

### `.opencode/skills/`

Contains reusable OpenCode skills shared by agents.

## Agent Roster

Primary agent:

- `omni-orchestrator`

Strategy and definition agents:

- `business-interpreter`
- `use-case-modeler`
- `prioritization-agent`
- `requirements-writer`

Design and architecture agents:

- `solution-architect`
- `data-schema-modeler`
- `api-contract-designer`
- `ui-ux-designer`

Implementation agents:

- `frontend-vue-engineer`
- `frontend-react-engineer`
- `backend-rust-engineer`
- `backend-python-engineer`
- `backend-csharp-engineer`
- `data-migration-engineer`
- `unit-test-generator`
- `e2e-test-engineer`

Legacy reverse-engineering agents:

- `legacy-python-analyst`
- `legacy-csharp-analyst`
- `schema-extractor`

Security and compliance agents:

- `sast-scanner`
- `dast-tester`
- `dependency-auditor`
- `privacy-compliance-reviewer`

QA and performance agents:

- `integration-tester`
- `load-simulator`
- `qa-validator`
- `uat-mimic`
- `accessibility-auditor`

DevOps, release, and observability agents:

- `pipeline-engineer`
- `infra-engineer`
- `local-env-engineer`
- `rollback-manager`
- `release-manager`
- `logging-strategist`
- `alerting-monitor`

Governance and documentation agents:

- `traceability-keeper`
- `technical-writer`

GitHub and PR agents:

- `codebase-explorer`
- `github-operator`
- `pr-validator`

## Skills

Reusable skills currently defined (19):

Process and governance:

- `agent-operating-contract`: shared anti-hallucination, safety, response-shape, and artifact-quality rules.
- `sdlc-handoffs`: phase gates G1–G12, handoff packet fields, artifact paths.
- `id-traceability`: `BC/UC/REQ/NFR/AC/TC/DEF/ADR` ID scheme and RTM schema.
- `stack-selection`: the always-ask stack rule and decision matrix.
- `adr-writing`: ADR creation, status transitions, failed-approach ADRs.
- `github-workflow`: registered repo, branch/PR conventions, merge-commit rules, `GITHUB_TOKEN` workflow.
- `dependency-selection`: package/framework selection with SPDX license posture and audit tools.
- `docs-structure`: documentation information architecture and release-notes template.
- `legacy-analysis`: read-only As-Is documentation for legacy repos.

Craft and quality:

- `model-allocation`: three-tier Chinese cloud model routing (MiMo 2.6 Pro, MiMo 2.6 Flash, DeepSeek V4 Flash).
- `requirements-quality`: Gherkin acceptance criteria, NFR taxonomy, testability lint.
- `api-design`: REST conventions, error envelope, pagination, idempotency, versioning.
- `data-modeling`: naming rules, expand/contract migrations, data lifecycle.
- `test-strategy`: test pyramid, traceability tags, synthetic-only test data.
- `security-review`: severity taxonomy, findings table, OWASP mapping, secret patterns.
- `observability-standards`: log schema, OpenTelemetry, SLI/SLO, no-alert-without-runbook.
- `ui-ux-standards`: WCAG 2.2 AA checklist, W3C design tokens, state matrix.
- `cicd-release`: required pipeline jobs, promotion gates, SemVer, rollback matrix.
- `pr-validation`: 12-row PR validation checklist (incl. local verification + manual-test approval) and the bounded fix loop.
- `local-environment`: project-driven local environment lifecycle (up/down, per-iteration test DBs, migrations, post-merge dev DB sync).
- `manual-test-plan`: per-delivery manual test document template, iteration loop, and approval gate.

## OpenCode Configuration

`opencode.json` is included in this repo with the following defaults:

- Default agent: `omni-orchestrator`
- Default model: `opencode/deepseek-v4.1-flash`
- Small model: `opencode/deepseek-v4.1-flash`
- Skills path: `.opencode/skills`
- Providers: Xiaomi MiMo (`mimo/...`), OpenCode Zen (`opencode/...`)
- Security permissions: three-tier model per `.omni/autonomy-policy.md` — the development-autonomy map allows reads/checks/tests/builds/project scripts/feature pushes/CI status; consequential actions (rm/mv/curl/docker compose/raw DB clients/merges/config) stop for approval; dangerous actions (force-push, `rm -rf`, repo create/delete, sudo) are blocked. Project-scoped paths and per-repo CI patterns are generated from the registry.
- External directory access: generated per project (`scripts/omni-refresh-permissions.py`) — project dir, registered repos, clone base, worktree root, and `/tmp/opencode` are allowed.

To customize, edit `opencode.json` directly or refer to `manual-opencode-setup.md` for the full configuration reference.

Required environment variables:

```text
GITHUB_TOKEN
XIAOMI_MIMO_API_KEY
OPENCODE_ZEN_API_KEY
```

- `GITHUB_TOKEN` is used for GitHub API operations only; SSH keys handle Git clone/fetch/push.
- `XIAOMI_MIMO_API_KEY` authenticates the `mimo` provider (Xiaomi MiMo API).
- `OPENCODE_ZEN_API_KEY` authenticates the `opencode` provider (OpenCode Zen).
- Do not commit real secret values.

### Model Allocation (3 tiers)

All Omni agents run on Chinese cloud models. Anthropic models and local runtimes (vLLM, Ollama, llama.cpp) are excluded by decision. Zen `-free` tiers are excluded because of daily usage limits and data-usage terms.

| Tier | Model | $/1M in / out | Context | Used for |
|---|---|---|---|---|
| T1 Thinkers | `kimi-code/k3.1-pro` | Kimi Code plan | 1M (Pro) | Strategy, requirements, architecture, schema/API design, UI/UX, legacy analysis, security analysis, PR validation |
| T2 Builders | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 | 1M / 384K | Backend/frontend code generation, unit tests, QA, DevOps, observability, documentation, schema extraction |
| T3 Operators | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 | 1M / 384K | Orchestration routing, codebase search, traceability, GitHub API operations |

| Work type | Model | Tier |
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
| Web image generation | `web-image-generator` (`opencode/deepseek-v4.1-flash`) + `seedream-5.5` | T2 + image |
| Codebase exploration | `opencode/deepseek-v4.1-flash` | T3 |
| Traceability governance | `opencode/deepseek-v4.1-flash` | T3 |
| GitHub operations | `opencode/deepseek-v4.1-flash` | T3 |

Rules:

- Every model ID must include its provider prefix (`mimo/...` or `opencode/...`).
- If a configured model is unavailable, stop and ask; never substitute silently.
- Keep model IDs in sync across agent frontmatter, `.omni/model-allocation-policy.md`, `opencode.json`, and `manual-opencode-setup.md`.
- A 1M-token context is a limit, not permission to load entire repositories blindly.

After creating or changing OpenCode config, agents, skills, or plugins, restart OpenCode. OpenCode loads these files at startup.

## Product Repository Onboarding

1. User creates private GitHub repositories manually.
2. User provides SSH URLs to the orchestrator.
3. Copy `.omni/orchestrator.config.example.json` to `.omni/orchestrator.config.json`.
4. Replace example repo URLs and paths.
5. Product repositories are cloned under the clone base path you chose (see `.omni/orchestrator.config.json`).
6. Agents work only with registered repositories.

Typical product repositories:

- Decision/control repo: requirements, ADRs, traceability, release notes.
- UI design repo: wireframes, UX specs, design tokens, prototypes.
- Frontend repo: Vue or React source code.
- Backend repo: Rust, Python, or C# source code.
- Optional legacy repo: cloned source for read-only As-Is analysis.

### Stack selection modes

Per product in `.omni/orchestrator.config.json`:

| `stack_selection_mode` | Behavior |
|---|---|
| `always_ask` (default) | The orchestrator asks for the stack each time |
| `auto_from_registry` | Uses the product's `stack` block — no prompt; recorded as an ADR |

```json
"stack_selection_mode": "auto_from_registry",
"stack": { "backend": "rust", "frontend": "vue", "notes": "Rust 1.96.0, Vue 3, Postgres 17" }
```

If `auto_from_registry` is set but the `stack` block is missing or incomplete, the orchestrator asks instead of guessing.

## Repository Security

This repo configures autonomous coding agents, so contributions are treated as
a security boundary. Current protections:

| Layer | Control |
|---|---|
| Contribution path | Fork + pull request only. Branch protection on `main` and `develop` requires 1 approving review, `CODEOWNERS` approval, and a passing `omni-validate` status check. Direct pushes are blocked for everyone except the owner (`enforce_admins: false`). |
| Merge policy | Merge commits only. Squash and rebase merges are disabled repo-wide (see `.omni/github-policy.md`). |
| History safety | Force-push and branch deletion blocked on protected branches. Conversation resolution required before merge. |
| CI gate | `.github/workflows/validate.yml`: JSON validity, agent structure, skill frontmatter, permission-map check, deterministic secret-pattern scan. |
| Secrets | `.gitignore` blocks `.env`, keys, and credential files. CI fails on committed secret patterns. Env var **names** only (`.omni/agent-operating-contract.md`). |
| Vulnerability intake | `SECURITY.md` + private vulnerability reporting. Blank issues disabled; structured bug/feature templates route security reports away from the public issue tracker. |
| Dependency updates | Dependabot for GitHub Actions (weekly). |
| Attack surface | Wiki and Projects disabled. Auto-merge disabled. Branches deleted on merge. |

Apply or audit the protection rules:

```bash
./scripts/apply-repo-security.sh          # apply (needs PAT with repo admin)
./scripts/apply-repo-security.sh --check  # report current state
```

The script requires the repo to be included in your GitHub fine-grained PAT
with **Administration: Read and write**. It prints exact instructions if not.

## GitHub Workflow

Recommended branch flow:

```text
feature/<requirement-id>-short-title -> develop -> release/<version> -> main
```

Allowed after repo registration:

- Clone registered repos.
- Create feature branches from `develop`.
- Commit and push feature branches.
- Open PRs to `develop`.
- Comment, label, approve, and validate PRs.
- Auto-merge passing PRs to `develop` using **merge commits** (the only allowed merge method — no squash, no rebase-merge).

Forbidden unless policy changes:

- Create repositories.
- Delete repositories.
- Force-push.
- Squash or rebase merges.
- Change repository visibility.
- Change branch protection.
- Merge to `main` without human approval.

## PR Validation Loop

1. Builder agent implements a requirement on a feature branch.
2. Builder opens a PR to `develop`.
3. `pr-validator` inspects the PR, requirements, acceptance criteria, ADRs, tests, security, dependencies, and traceability.
4. If validation fails, it comments exact failures and routes the PR back for fixes.
5. Builder pushes fixes to the same branch.
6. `pr-validator` reviews again.
7. When validation passes, the PR may be merged automatically into `develop`.
8. Merge to `main` remains human-approved.

## Local-first delivery loop

1. The orchestrator spawns builders on a candidate branch/worktree (`worktrees.root`, default `<project>/.worktrees/`).
2. `local-env-engineer` brings up the environment (`local_env`) and creates a per-iteration test database via the project's migration script.
3. Builders and test agents implement, migrate, and test autonomously; the orchestrator stops only on a problem decision, a blocked action, or a human-only action.
4. `qa-validator` writes the manual test document (`<repo>/docs/qa/manual-tests/<delivery>.md`, template in `manual-test-plan`) and registers it in the decision_logs index.
5. The user tests manually and reports problems; fixes + document updates are appended (problem points emphasized) until the user approves.
6. After approval, the approved candidate PR is merged to `develop` (merge commit).
7. After the merge, `local-env-engineer` syncs the local dev database with the project's migration script.

Release and deploy commands are the user's responsibility.

## Verification Commands

Useful local checks for this repository:

```bash
python3 -m json.tool opencode.json >/dev/null
python3 -m json.tool .omni/orchestrator.config.json >/dev/null
python3 -m json.tool .omni/orchestrator.config.example.json >/dev/null
python3 -m json.tool .omni/repo-registry.schema.json >/dev/null
git diff --check
python3 scripts/check-permissions.py        # permission map + mirrors (--no-global before global sync)
./scripts/omni-refresh-permissions.py --check  # project permissions in sync
./scripts/apply-repo-security.sh --check   # remote protection state
```

## Notes for Future Builders

- Do not generate product code in this repo.
- Do not commit secrets.
- Keep agent files focused and separate.
- Ask before adding optional plugins.
- Validate OpenCode config against `https://opencode.ai/config.json` after changes.
- After editing `opencode.json`, `.opencode/agent/*.md`, or `.opencode/skills/**/SKILL.md`, restart OpenCode.
