# Blueprint: Omni-Agent-Builder

## 1. Purpose

Omni-Agent-Builder is a meta-project whose only responsibility is to configure OpenCode and define a complete set of specialized agents for creating, maintaining, documenting, reviewing, and reverse-engineering software products.

This repository is not a product-code repository. It must not contain generated frontend, backend, UI, or decision-log artifacts for the products built by the agents. Those artifacts live in separate GitHub repositories created on demand by the user and then registered with the orchestrator.

The intended result is an OpenCode-based software factory where a primary orchestrator coordinates many specialized agents across requirements, architecture, UI, frontend, backend, testing, security, DevOps, observability, documentation, GitHub operations, and PR validation.

## 2. Core Principles

1. **OpenCode-native first**: Use OpenCode agents, skills, commands, permissions, provider configuration, and MCP integration before introducing custom plugins.
2. **Separate concerns**: Keep agent-system configuration, decision logs, UI design, frontend code, backend code, and legacy source code in separate repositories.
3. **User-created repositories only**: Agents must never create GitHub repositories. The orchestrator asks the user to create private repos and then records the repo information.
4. **Automatic GitHub workflow after registration**: Once repos are registered, agents may automatically clone, branch, commit, push, open PRs, comment on PRs, validate PRs, and merge passing PRs into `develop`.
5. **Human gate for critical operations**: Merges to `main`, production deployment, rollback execution, repo creation, repo deletion, and force-push remain human-approved.
6. **Stack selection is interactive**: The orchestrator must ask the user which stack to use for each product or major feature. It may recommend, but not silently decide.
7. **Language-specialized, not framework-locked**: Engineering agents specialize by language or frontend ecosystem, but must not be hardcoded to one framework/package. They inspect the repo, recommend current stable/LTS options, explain tradeoffs, ask before major dependencies, and record decisions.
8. **Decision records are first-class artifacts**: Important human and agent decisions are documented in a separate decision/control repo using ADR-style Markdown documents.
9. **Secrets are environment variables**: Secrets must not be committed. OpenCode and Omni config files may reference environment variables, but must not contain raw secret values.
10. **GitHub API access uses `GITHUB_TOKEN` only**: SSH keys are used for Git clone/push. GitHub API operations such as PR creation/comments/labels/merge should use `GITHUB_TOKEN`.

## 3. Target Repository Model

All product-related repositories should be cloned under:

```text
~/omni-projects/<repo>
```

Example product workspace:

```text
~/omni-projects/my-product-decisions
~/omni-projects/my-product-ui
~/omni-projects/my-product-frontend
~/omni-projects/my-product-backend
~/omni-projects/my-product-legacy
```

The user creates private GitHub repositories on demand and provides the SSH URLs to the orchestrator. The orchestrator records them in an Omni-specific config file, not in `opencode.json`.

Recommended file:

```text
.omni/orchestrator.config.json
```

Conceptual shape:

```json
{
  "projects": {
    "example-product": {
      "clone_base_path": "~/omni-projects",
      "stack_selection_mode": "always_ask",
      "repos": {
        "decision_logs": {
          "ssh_url": "git@github.com:org/example-product-decisions.git",
          "local_path": "~/omni-projects/example-product-decisions",
          "purpose": "strategy, requirements, ADRs, traceability, release notes"
        },
        "ui_design": {
          "ssh_url": "git@github.com:org/example-product-ui.git",
          "local_path": "~/omni-projects/example-product-ui",
          "purpose": "wireframes, design tokens, UX specs, exported prototypes"
        },
        "frontend": {
          "ssh_url": "git@github.com:org/example-product-frontend.git",
          "local_path": "~/omni-projects/example-product-frontend",
          "purpose": "frontend source code"
        },
        "backend": {
          "ssh_url": "git@github.com:org/example-product-backend.git",
          "local_path": "~/omni-projects/example-product-backend",
          "purpose": "backend source code"
        },
        "legacy": {
          "ssh_url": "git@github.com:org/example-product-legacy.git",
          "local_path": "~/omni-projects/example-product-legacy",
          "purpose": "legacy source code for as-is analysis"
        }
      },
      "branch_strategy": {
        "development": "develop",
        "release_prefix": "release/",
        "production": "main"
      },
      "github": {
        "api_auth_env": "GITHUB_TOKEN",
        "auto_merge_to_develop": true,
        "human_approval_required_for_main": true
      }
    }
  }
}
```

This file is Omni-specific. It must not be placed directly inside `opencode.json` because OpenCode validates its config strictly and rejects unknown top-level keys.

## 4. Secret and Environment Variable Policy

All secrets must be provided through environment variables. Config files may reference variable names but must not contain raw values.

Required or likely environment variables:

```text
GITHUB_TOKEN
OPENCODE_ZEN_API_KEY
OPENCODE_API_KEY
```

Optional environment variables for future integrations:

```text
XIAOMI_MIMO_API_KEY
POSTGRES_READONLY_URL
SQLSERVER_READONLY_URL
REDIS_URL
RABBITMQ_URL
AZURE_OPENAI_API_KEY
AZURE_OPENAI_ENDPOINT
```

Rules:

- No agent may write secret values to Markdown docs, ADRs, logs, shell history snippets, PR comments, or config files.
- Database analysis must use read-only credentials only.
- If a required environment variable is missing, the agent must stop and ask the user to configure it.
- `GITHUB_TOKEN` is the only approved GitHub API authentication mechanism for PR operations.
- SSH keys on the machine are used for Git clone/fetch/push.

## 5. OpenCode Configuration Strategy

The project should define a valid OpenCode config at:

```text
opencode.json
```

Important OpenCode schema facts:

- Use `provider`, not `providers`.
- Use `plugin`, not `plugins`.
- Use `agent`, not `agents`.
- Every model ID must include a provider prefix, such as `opencode/deepseek-v4.1-flash`.
- Unknown top-level fields are invalid.
- Project-specific Omni metadata belongs in `.omni/orchestrator.config.json`.

Conceptual `opencode.json` skeleton:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "opencode/deepseek-v4.1-flash",
  "small_model": "opencode/deepseek-v4.1-flash",
  "default_agent": "omni-orchestrator",
  "provider": {
    "opencode": {
      "name": "OpenCode Zen",
      "options": {
        "baseURL": "https://opencode.ai/zen/v1",
        "apiKey": "{env:OPENCODE_ZEN_API_KEY}"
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
          "modalities": { "input": ["text", "image", "video"], "output": ["text"] }
        },
        "glm-5.4": {
          "name": "GLM-5.4",
          "limit": { "context": 1048576, "output": 131072 },
          "modalities": { "input": ["text", "image", "pdf"], "output": ["text"] }
        }
      }
    }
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
      "git init*": "deny",
      "gh repo create*": "deny",
      "git remote add*": "deny",
      "git push --force*": "deny",
      "git push -f*": "deny",
      "rm -rf*": "deny"
    },
    "external_directory": {
      "*": "ask",
      "~/omni-projects/**": "allow"
    }
  },
  "skills": {
    "paths": [".opencode/skills"]
  },
  "mcp": {
    "playwright": {
      "type": "local",
      "command": ["npx", "-y", "@playwright/mcp"],
      "enabled": false
    }
  }
}
```

The implementation AI must validate against `https://opencode.ai/config.json` before writing final config.

## 6. Cloud Model Strategy

Omni uses Chinese cloud models only — no Anthropic models, no local runtimes (vLLM/Ollama/llama.cpp), and no Zen `-free` tiers (daily usage limits; data may be used for model improvement). The active providers are OpenCode Zen (`opencode/...`, `OPENCODE_ZEN_API_KEY`) and OpenCode Go (`opencode-go/...`, `OPENCODE_API_KEY`); Xiaomi MiMo (`mimo/...`) remains optional/manual only.

The model tiers are:

| Tier | Model | Context | Role |
|---|---|---|---|
| T1-Doer (Thinkers — primary) | `opencode/deepseek-v4.1-flash` | 1M / 384K output | Primary autonomous thinker and gatekeeper: strategy, requirements, architecture, schema/API design, legacy analysis, primary security analysis, PR gate decision |
| T1-Design (Thinkers — design) | `opencode-go/minimax-m4` | 1M / 262K output | UI/UX design specialist (multimodal text/image/video) |
| T1-Critic (Thinkers — reviewer) | `opencode-go/glm-5.4` | 1M / 131K output | Read-only advisory second reviewer for security analysis and PR validation |
| T2 Builders | `opencode/deepseek-v4.1-flash` | 1M / 384K output | Code/test/config generation, QA, DevOps, observability, documentation |
| T3 Operators | `opencode/deepseek-v4.1-flash` | 1M / 384K output | Orchestration routing, codebase search, traceability, GitHub operations |

A 1M-token context window is still a limit. Agents must not blindly load entire large repositories. They should use selective exploration, chunking, summaries, and dedicated codebase search/explorer behavior when needed.

Recommended allocation:

| Agent Type | Model | Tier | Reasoning |
|---|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 | High-frequency calls; cheap and fast |
| Backend/Frontend code generation | `opencode/deepseek-v4.1-flash` | T2 | High-volume code output with agentic tool use |
| Code review / PR validation — gate | `opencode/deepseek-v4.1-flash` | T1-Doer | Single gatekeeper for approve/needs-work |
| Code review / PR validation — second reviewer | `opencode-go/glm-5.4` | T1-Critic | Read-only advisory high-recall findings |
| Unit test generation | `opencode/deepseek-v4.1-flash` | T2 | Same builder profile as implementation |
| SAST security scanning — primary | Rule engine + `opencode/deepseek-v4.1-flash` | T1-Doer | Prefer deterministic scanners; LLM assists triage |
| SAST security scanning — second reviewer | `opencode-go/glm-5.4` | T1-Critic | Read-only advisory findings |
| UI/UX design | `opencode-go/minimax-m4` | T1-Design | Multimodal design specialist (text/image/video) |
| Complex architecture decisions | `opencode/deepseek-v4.1-flash` | T1-Doer | Strong autonomous long-horizon reasoning |
| Codebase search / explorer | `opencode/deepseek-v4.1-flash` | T3 | Fast, low-cost classification and search |
| Documentation / librarian | `opencode/deepseek-v4.1-flash` | T2 | Documentation synthesis |
| Logging strategy / observability | `opencode/deepseek-v4.1-flash` | T2 | Close to implementation and code instrumentation |

If a configured model is unavailable, the orchestrator must not silently substitute; it must ask the user. See `.omni/model-allocation-policy.md` for the complete per-agent roster and the do-not-use list (deprecated Zen models: `gemini-3-pro`, `kimi-k2.5`, `glm-5`, `minimax-m2.5`; Kimi models removed; MiMo optional/manual only).

## 7. Agent File Strategy

Use one Markdown file per agent under:

```text
.opencode/agent/<agent-name>.md
```

Each agent file should include frontmatter similar to:

```markdown
---
description: Short description of when to use this agent.
mode: subagent
model: opencode/deepseek-v4.1-flash
permission:
  edit: ask
  bash: ask
---

Agent prompt body here.
```

The primary orchestrator should use:

```markdown
---
description: Primary Omni orchestrator for coordinating product creation workflows.
mode: primary
model: opencode/deepseek-v4.1-flash
---
```

## 8. Complete Agent Roster

### Primary Agent

1. `omni-orchestrator`
   - Coordinates all workflows.
   - Asks stack and repo questions.
   - Reads `.omni/orchestrator.config.json`.
   - Delegates to specialized agents.
   - Enforces repo boundaries and GitHub workflow.
   - Maintains decision-log discipline.

### Layer 1: Strategy and Definition

2. `business-interpreter`
   - Converts raw user briefs, transcripts, emails, or notes into a Business Context Document.

3. `use-case-modeler`
   - Creates actors, use cases, basic flows, alternative flows, exception flows, and use case diagrams.

4. `prioritization-agent`
   - Ranks work using MoSCoW or another explicitly chosen prioritization model.

5. `requirements-writer`
   - Produces SRS documents with functional requirements, non-functional requirements, and acceptance criteria.

### Layer 2: Design and Architecture

6. `solution-architect`
   - Produces HLDs, architectural options, technology selection matrices, deployment topology, and major tradeoffs.
   - Must ask for stack confirmation or delegation before finalizing stack choices.

7. `data-schema-modeler`
   - Produces ERDs, data dictionaries, schema evolution plans, migration strategy, indexing strategy, and data-quality rules.

8. `api-contract-designer`
   - Produces OpenAPI/Swagger, GraphQL, gRPC, or other API contracts based on selected architecture.

9. `ui-ux-designer`
   - Produces user journeys, wireframes, accessibility notes, design tokens, component specs, and exported prototype artifacts.

### Layer 3: Implementation Builders

10. `frontend-vue-engineer`
    - Builds Vue-based frontend code.
    - Must inspect existing repo conventions and recommend current stable/LTS frontend packages.
    - Must not assume Vite, Nuxt, Pinia, or any package without repo evidence or approval.

11. `frontend-react-engineer`
    - Builds React-based frontend code.
    - Must inspect existing repo conventions and recommend current stable/LTS packages.
    - Must not assume Next.js, Redux, Zustand, or any package without repo evidence or approval.

12. `backend-rust-engineer`
    - Builds Rust backend code.
    - Must inspect the repo and recommend suitable stable Rust ecosystem choices.
    - Must not assume Axum, Actix, Rocket, Tokio, SQLx, Diesel, or any package without repo evidence or approval.

13. `backend-python-engineer`
    - Builds Python backend code.
    - Must inspect the repo and recommend suitable stable Python ecosystem choices.
    - Must not assume FastAPI, Django, Flask, SQLAlchemy, Pydantic, or any package without repo evidence or approval.

14. `backend-csharp-engineer`
    - Builds C# backend code.
    - Must inspect the repo and recommend suitable current LTS .NET choices.
    - Must not assume Minimal APIs, Controllers, EF Core, Dapper, Clean Architecture, or any package without repo evidence or approval.

15. `unit-test-generator`
    - Writes native unit tests for the selected language/framework.
    - Rust: native Rust test tools.
    - Python: native Python test tools.
    - C#: native .NET test tools.
    - Frontend: native JS/TS test tools.

No `backend-node-typescript-engineer` is planned. TypeScript/JavaScript are frontend-focused in this system unless the user later changes this decision.

### Layer 3.5: Legacy Reverse Engineering

16. `legacy-python-analyst`
    - Analyzes cloned Python 2/3 legacy repos and produces As-Is architecture documents.

17. `legacy-csharp-analyst`
    - Analyzes cloned .NET Framework/Core legacy repos and produces As-Is architecture documents.

18. `schema-extractor`
    - Extracts database schema, ERDs, relationships, indexes, constraints, and data dictionaries using read-only credentials only.

### Layer 4: Security and Integrity

19. `sast-scanner`
    - Reviews source code and diffs for secure coding issues, OWASP risks, injection, XSS, secrets, unsafe deserialization, auth bugs, and insecure config.

20. `dast-tester`
    - Tests staging URLs and API endpoints for runtime security issues using safe, approved techniques.

21. `dependency-auditor`
    - Reviews dependency manifests and lockfiles for CVEs, abandoned packages, risky licenses, and safer upgrade paths.

### Layer 5: Testing, QA, and Performance

22. `integration-tester`
    - Creates and runs integration tests across backend, database, external services, APIs, and frontend where applicable.

23. `load-simulator`
    - Creates load/performance test plans and scripts based on NFRs and expected traffic.

24. `qa-validator`
    - Validates implementation against SRS and acceptance criteria.

25. `uat-mimic`
    - Simulates business-user acceptance and checks whether the delivered workflow solves the actual business problem.

### Layer 6: DevOps, Release, and Rollback

26. `pipeline-engineer`
    - Creates CI/CD pipelines, build/test/release workflows, and environment promotion logic.

27. `rollback-manager`
    - Produces rollback plans and health checks.
    - Must not execute production rollback without human approval.

### Layer 7: Observability

28. `logging-strategist`
    - Defines structured logging schemas, OpenTelemetry strategy, correlation IDs, PII rules, retention, and log routing.

29. `alerting-monitor`
    - Defines SLIs/SLOs, dashboards, alert rules, synthetic checks, and incident thresholds.

### Layer 8: Governance and Documentation

30. `traceability-keeper`
    - Maintains the Requirements Traceability Matrix linking business context, use cases, requirements, tests, PRs, ADRs, and releases.

31. `technical-writer`
    - Produces developer docs, onboarding docs, API docs, MkDocs/ReadTheDocs content, and release notes.

### GitHub and PR Operations

32. `codebase-explorer`
    - Performs read-only codebase exploration and classification for registered repositories.
    - Uses fast, low-cost cloud reasoning for structure discovery, conventions, build/test command identification, and implementation evidence gathering.

33. `github-operator`
    - Performs GitHub API operations using `GITHUB_TOKEN` only.
    - Creates PRs, comments, labels, requests reviews, inspects PR status, and merges to `develop` when allowed.

34. `pr-validator`
    - Reviews PRs against requirements, ADRs, acceptance criteria, tests, lint/build status, security, dependencies, and traceability.
    - Comments failures on the PR.
    - Sends failed PRs back to the coding agent (max 3 loops, then human escalation).
    - Approves and allows auto-merge to `develop` (merge commits) when all checks pass.

### Extended Quality, Release, and Compliance (added 2026-09-28)

35. `e2e-test-engineer`
    - Browser-level E2E tests for critical user journeys using the repo's chosen tooling (Playwright-class).

36. `release-manager`
    - Owns `omni-release`: SemVer versioning, `release/*` branches, changelog aggregation, human-approval handoff for `main`.

37. `data-migration-engineer`
    - Implements expand/contract database migrations, batched backfills, and rollback steps.

38. `accessibility-auditor`
    - Audits delivered UI against WCAG 2.2 AA with evidence-based findings.

39. `privacy-compliance-reviewer`
    - GDPR-focused privacy review: processing inventory, lawful basis, retention, minimization, data-subject rights hooks.

40. `infra-engineer` (added 2026-11-01)
    - Provisions and manages infrastructure (VMs, networking, k3s, deployment plumbing) on a local homelab or cloud providers (AWS/GCP/Azure/Hetzner/DigitalOcean) with OpenTofu/Terraform + Ansible + cloud-init. Plan-first, approval-gated, never handles secrets. Invoked on demand (no fixed gate).

41. `local-env-engineer` (added 2026-11-02)
    - Brings up the project's local environment and manages local test/dev databases via project-defined `local_env` scripts (engine/runtime/provider-agnostic). Creates per-iteration test databases, runs migrations, verifies ledgers/health, and syncs the local dev database after merges. Invoked on demand.

## 9. GitHub Workflow

### Branches

Recommended branch model:

```text
feature/<requirement-id>-short-title -> develop -> release/<version> -> main
```

Rules:

- Agents create feature branches from `develop`.
- Agents open PRs to `develop`.
- Passing PRs may be automatically merged into `develop`.
- Release branches are created from `develop` when preparing a release.
- Merge to `main` requires human approval.
- Force-push is forbidden.
- Repo creation and deletion are forbidden for agents.

### GitHub API

Agents must use `GITHUB_TOKEN` for GitHub API operations.

Acceptable operations after repo registration:

- Create PR.
- Read PR metadata.
- Comment on PR.
- Add or remove labels.
- Request changes.
- Approve PR.
- Merge passing PR to `develop`.

Forbidden operations unless a future policy explicitly allows them:

- Create repository.
- Delete repository.
- Change repository visibility.
- Modify branch protection.
- Force-push.
- Merge to `main` without human approval.

## 10. PR Validation Loop

1. Orchestrator assigns a requirement to a builder agent.
2. Builder agent checks the registered repo and creates a feature branch from `develop`.
3. Builder implements the change, runs local verification, commits, pushes, and opens a PR.
4. `pr-validator` receives the PR, requirement ID, ADR links, and acceptance criteria.
5. `pr-validator` checks out the PR branch locally.
6. `pr-validator` validates the diff against the requested scope.
7. `pr-validator` runs appropriate build/test/lint/security/dependency checks.
8. If validation fails:
   - It comments exact failures on the PR.
   - It applies a needs-work label if available.
   - The orchestrator returns the task to the original builder/fixer agent.
9. Builder fixes the same branch and pushes new commits.
10. `pr-validator` re-runs the review.
11. Loop continues until pass.
12. If validation passes:
   - `pr-validator` comments approval.
   - `github-operator` merges to `develop` automatically.
   - Orchestrator updates decision logs and traceability records.

## 11. Decision Logging Strategy

The decision/control repo is the source of truth for requirements, ADRs, plans, outcomes, traceability, and releases.

Recommended structure inside a product decision repo:

```text
docs/
  business-context/
  use-cases/
  requirements/
  architecture/
  api-contracts/
  data-models/
  ui-ux/
  adr/
  traceability/
  qa/
  release-notes/
```

ADR template:

```markdown
# ADR: [Title]

**Status**: Proposed | Accepted | Superseded | Deprecated
**Date**: YYYY-MM-DD
**Project**: [Project Name]
**Related Requirement(s)**: [IDs]
**Related PR(s)**: [Links]

## Context

What problem, constraint, or tradeoff caused this decision?

## Options Considered

1. Option A - pros/cons
2. Option B - pros/cons
3. Option C - pros/cons

## Decision

What was chosen and why?

## Consequences

Positive and negative consequences.

## Implementation Notes

Filled after implementation. Include delivered PRs, deviations, test results, and follow-up work.
```

Agents must create or update ADRs for:

- Stack selection.
- Major dependency introduction.
- Architecture decisions.
- Database design decisions.
- API contract decisions.
- Security-sensitive decisions.
- Deployment/rollback decisions.
- Legacy migration decisions.
- Significant failed approaches that should not be repeated.

## 12. Dependency Selection Policy

Every engineering agent must follow this policy:

1. Inspect the existing repo first.
2. Prefer existing conventions and dependencies.
3. If greenfield, recommend current stable/LTS options.
4. Present tradeoffs before adding major packages.
5. Ask the user or orchestrator before introducing high-impact dependencies.
6. Record accepted choices in an ADR.
7. Avoid obsolete, unmaintained, or insecure packages.
8. Prefer boring, stable, well-documented dependencies over novelty unless there is a clear reason.

## 13. Legacy Reverse Engineering Policy

Legacy repos are cloned locally under the standard clone base path. Legacy analysts produce As-Is documentation before migration or rewrite work starts.

Outputs should include:

- System overview.
- Main modules and responsibilities.
- Entry points.
- API inventory.
- Database access map.
- Queue/job topology.
- Dependency graph.
- Class/module hierarchy where useful.
- Critical flows.
- Technical debt hotspots.
- Security risks.
- Migration recommendations.

Legacy analysis must not modify legacy source code unless explicitly requested.

## 14. Skills to Create

Reusable skills should live under:

```text
.opencode/skills/<skill-name>/SKILL.md
```

Recommended skills (22 as of 2026-12-22):

Process and governance:

1. `agent-operating-contract` — shared anti-hallucination, safety, response-shape, repository-interaction, and artifact-quality rules.
2. `sdlc-handoffs` — phase gates G1–G12, handoff packet fields, artifact paths.
3. `id-traceability` — BC/UC/REQ/NFR/AC/TC/DEF/ADR ID scheme and RTM schema.
4. `stack-selection` — the always-ask stack rule and decision matrix.
5. `adr-writing` — ADR creation, status transitions, failed-approach ADRs.
6. `github-workflow` — registered repo, branch/PR conventions, merge-commit rules, `GITHUB_TOKEN` workflow.
7. `dependency-selection` — package/framework selection with SPDX license posture and audit tools.
8. `docs-structure` — documentation information architecture and release-notes template.
9. `legacy-analysis` — how to produce As-Is documentation.
10. `model-allocation` — Chinese cloud model routing: T1-Doer (`opencode/deepseek-v4.1-flash`), T1-Design (`opencode-go/minimax-m4`), T1-Critic (`opencode-go/glm-5.4`), T2/T3 (`opencode/deepseek-v4.1-flash`).

Craft and quality:

11. `requirements-quality` — Gherkin acceptance criteria, NFR taxonomy, testability lint.
12. `api-design` — REST conventions, error envelope, pagination, idempotency, versioning.
13. `data-modeling` — naming rules, expand/contract migrations, data lifecycle.
14. `test-strategy` — test pyramid, traceability tags, synthetic-only test data.
15. `security-review` — severity taxonomy, findings table, OWASP mapping, secret patterns.
16. `observability-standards` — log schema, OpenTelemetry, SLI/SLO, no-alert-without-runbook.
17. `ui-ux-standards` — WCAG 2.2 AA checklist, W3C design tokens, state matrix.
18. `cicd-release` — required pipeline jobs, promotion gates, SemVer, rollback matrix.
19. `pr-validation` — 12-row PR validation checklist (incl. local verification + manual-test approval) and the bounded fix loop.
20. `local-environment` — project-driven local environment lifecycle and local test/dev database management (`local_env`).
21. `manual-test-plan` — per-delivery manual test document, iteration loop, and approval-gated merge.
22. `typescript-quality` — Matt Pocock-inspired TS frontend guidance: strict compiler baseline, boundary parsing, sound state modeling, typed React/Vue components, type-level tests, `ts-reset` caveat (Node/TS backend remains excluded).

## 15. Commands to Consider

OpenCode commands can be added later in `opencode.json`. Recommended commands:

- `omni-onboard-product`: register product repos after the user creates them.
- `omni-new-feature`: start strategy/design/build flow for a feature.
- `omni-as-is`: run legacy analysis.
- `omni-pr-review`: validate a PR.
- `omni-release`: prepare release branch and release notes.
- `omni-update-traceability`: refresh RTM.

## 16. Implementation Roadmap

### Phase 0: Blueprint and Policy Foundation

- Create this blueprint.
- Create `.omni` policy documents.
- Create valid `opencode.json`.
- Confirm required environment variables (`OPENCODE_ZEN_API_KEY`, `OPENCODE_API_KEY`, `GITHUB_TOKEN`).

### Phase 1: Agent Skeletons

- Create all agent Markdown files.
- Give each agent clear responsibility, inputs, outputs, boundaries, and permissions.
- Keep prompts maintainable and focused.

### Phase 2: Core Orchestrator Flow

- Implement `omni-orchestrator` prompt.
- Implement repo registration behavior.
- Implement stack-selection behavior.
- Implement delegation rules.

### Phase 3: GitHub and PR Loop

- Implement `github-operator`.
- Implement `pr-validator`.
- Validate with a dry run on a test repo.

### Phase 4: Strategy and Design Layers

- Validate business-context to requirements flow.
- Validate requirements ranking and traceability.
- Validate architecture/API/data/UI design outputs.

### Phase 5: Engineering Agents

- Validate Rust backend agent.
- Validate Python backend agent.
- Validate C# backend agent.
- Validate Vue frontend agent.
- Validate React frontend agent.
- Validate unit-test generator.

### Phase 6: Legacy and Governance

- Validate legacy Python analysis.
- Validate legacy C# analysis.
- Validate schema extraction using read-only env vars.
- Validate ADR and traceability updates.

### Phase 7: Security, QA, DevOps, Observability

- Validate SAST, DAST, dependency auditing.
- Validate integration/load/QA/UAT agents.
- Validate pipeline, rollback, logging, and alerting agents.

## 17. Known Conflicts Resolved

1. **Agent count**: The system is not limited to 24 or 25 agents. The roster includes 41 named agents (34 original + 5 added in the 2026-09-28 audit — E2E testing, release management, data migrations, accessibility, privacy compliance — + infra-engineer 2026-11-01 + local-env-engineer 2026-11-02) including codebase exploration, GitHub, and PR-specific agents.
2. **Node/TypeScript backend**: Excluded. TypeScript/JavaScript are frontend-focused unless this decision changes later.
3. **Repo creation**: User creates repos. Agents never create repos.
4. **GitHub authentication**: `GITHUB_TOKEN` only for API operations; SSH keys for Git transport.
5. **Automatic merge**: Passing PRs may auto-merge to `develop`.
6. **Main branch**: Merge to `main` remains human-approved.
7. **Secrets**: Environment variables only; no secrets committed.
8. **Framework lock-in**: Disallowed. Agents must recommend stable/LTS choices after inspection.
9. **OpenCode config shape**: Use current OpenCode schema fields: `provider`, `plugin`, and `agent`.

## 18. Builder Instructions for the Next AI

When implementing this blueprint:

1. Do not create product repos.
2. Do not create generated product code.
3. Work only in this Omni-Agent-Builder repo.
4. Create OpenCode config and agent files iteratively.
5. Validate config against OpenCode schema.
6. Keep secrets as environment-variable references only.
7. Ask before adding optional plugins.
8. Prefer many small, focused agent files over one large prompt.
9. After changing OpenCode config, agent files, skills, or plugins, remind the user to restart OpenCode because config is loaded at startup.
