# Omni Multi-Project Operating Model

**Status:** Draft v0.2 — 2026-12-20

**Applies to:** Omni `v0.5.0` development (develop `6bc78dd`), 42 agents, 21 skills

**Audience:** product owner/operator, Omni orchestrator, specialist agents

This document describes how to run Omni as a multi-project software factory on a
single VM: four repositories per product, per-project model tiers, sandboxed
execution, remote access, and monitoring/completeness reporting.

It separates **current capabilities** from **planned control-plane features**.

> **Implementation status (2026-12-20):** the project-side first slice is implemented in this branch — `scripts/omni-init.py`, `scripts/omni-set-tiers.py`, `scripts/omni-tier-agents.json`, installer links, and unittest coverage. It bootstraps and validates a project on a ready base VM via `omni-init --skip-vm`. Base-VM/project-container provisioning, public-key installation, persistent VM environment, the `omni-open` wrapper, remote-access instructions, and `omni-control` remain planned.

---

## 1. Summary

Two stages:

1. **Base Omni VM.** Provision a VM — Proxmox (default) or a local hypervisor
   VM — and install OpenCode + Omni (42 agents, 21 skills) globally. OpenCode
   provider definitions, model catalog, agents, and skills live at this level.
2. **Project bootstrap.** From the operator machine, run the global `omni-init`
   command (installed with Omni; no extra repo). It asks the project questions
   once, validates every required item, creates/uses the base VM, creates a
   project container (or `--vm-per-project`), clones the four repos into the
   project directory, writes `.omni/` and `.opencode/`, reserves ports,
   configures deployment targets and persistent environment, and checks the
   execution-ready documents. It refuses to start agents until everything is
   present.

- **One base VM** is the Docker host; **one container per project**. No
  environment or VM per repository.
- The **project directory** contains the four repos plus `.omni/`,
  `.omni-local/`, `.opencode/`, and `.worktrees/`.
- Model **tiers** are per project; provider definitions are global at OpenCode
  level; keys are injected from the project's `.omni-local/env`.
- The owner approves the documents in `decision_logs` and says **"go"**; after
  that, agents run without questions.
- **GitHub** repo creation, visibility, and branch protection remain human.
- **`develop`** auto-merge is allowed after CI/tests and manual-test approval;
  `main` and production deploy remain human.
- Kimi, OpenCode Zen, and Xiaomi MiMo API keys are supported. Claude, if ever
  used, is accessed only through OpenCode Zen; local models are excluded.

---

## 2. Principles

1. **Project-scoped, repo-aware.** The orchestrator reads the registry and works
   only on registered repositories.
2. **One environment per project.** All four repositories share a project
   container (or VM). Never one environment or VM per repository.
3. **Full freedom inside the sandbox.** The agent may install dependencies,
   edit, run tests, commit, and push feature branches inside the sandbox. The
   host, secrets, `main`, and production deployment stay outside.
4. **No questions after "go".** All doubts must be resolved in the
   execution-ready documents and bootstrap validation. During the build the
   agent does not ask; it stops only on a blocker.
5. **No silent model substitution.** One model per tier. If a model/provider is
   unavailable or quota-exhausted, stop and report.
6. **Secrets are untracked and injected at runtime.** `.omni-local/` sits at
   the project root, outside the four repos, and is never committed or printed.
7. **Human gates remain:** manual-test approval, merge to `main`, production
   deploy, repository creation, visibility, and branch protection.
8. **Bounded autonomy.** Every task has a done-when, time budget, token/cost
   budget, retry limit, and kill switch.
9. **Evidence first.** ADRs, RTM, tests, PRs, and manual-test documents are the
   completion record. Files are the memory.

---

## 3. Architecture

```
Operator machine
  └── omni-init (global, installed with Omni)
        ├── Proxmox API token (preferred) / SSH fallback
        └── creates/uses the base Omni VM
              ├── OpenCode + Omni global install (providers, agents, skills)
              ├── Docker/Podman
              ├── container: project-a
              │     └── /workspace (project root)
              │           ├── decision_logs/
              │           ├── backend/
              │           ├── frontend/
              │           ├── ui_ux/
              │           ├── .omni/          (manifest, registry, tiers)
              │           ├── .omni-local/    (untracked secrets + existing SSH keys)
              │           ├── .opencode/agent/
              │           └── .worktrees/
              ├── container: project-b
              └── omni-control (task ledger, dashboard, notifications — planned)

Remote access: operator configures Tailscale or Cloudflare Tunnel + Access;
omni-init prints the steps and verifies the connection.
```

---

## 4. Project directory and repositories

```
~/workspace/<product>/
├── .omni/
│   ├── orchestrator.config.json   # Omni repo registry
│   ├── project.yaml               # product, stack, ports, deploy targets
│   └── tiers.json                 # T1/T2/T3 model selection
├── .omni-local/                   # secrets; never tracked; sibling of the repos
│   ├── env                        # model keys, GitHub PAT, Proxmox token, deploy tokens
│   └── ssh/                       # existing deploy SSH keys (600)
├── .opencode/agent/               # project-local tier overrides
├── .worktrees/
├── decision_logs/
├── backend/
├── frontend/
└── ui_ux/
```

`.omni-local/` is at the **project root**, a sibling of the four repositories — not
inside any of them. If the project root itself is a git repository, add
`.omni-local/` to `.git/info/exclude`; never add it to any product repository.

| Repository | Registry role | Contents |
|---|---|---|
| `decision_logs` | `decision_logs` | requirements/SRS, ADRs, RTM, QA reports, manual tests, release notes, activity log |
| `backend` | `backend` | API/services, database migrations, backend tests |
| `frontend` | `frontend` | web application, frontend tests |
| `ui_ux` | `ui_design` | wireframes, UX flows, design tokens, accessibility specs, prototypes |

The registry role remains `ui_design`; the GitHub repository may be named
`ui_ux`.

### 4.1 Branch model

```
feature/<REQ-ID>-slug -> develop -> release/<version> -> main
```

- Merge commits only; no squash, no rebase-merge, no force-push.
- `develop`, `main`, `release/*` are protected.
- Agents push only `feature/*` branches and open PRs to `develop`.
- Merge to `main` and production deploy remain human actions.

### 4.2 `decision_logs` layout

```
docs/
  requirements/SRS.md
  adr/ADR-NNNN-*.md
  traceability/rtm.md
  traceability/activity-log.md
  execution/<feature>.md        # execution-ready specification
  qa/
  release-notes/
```

### 4.3 Project manifest (`.omni/project.yaml`)

Non-secret operational manifest written by `omni-init`:

```yaml
product: acme
stack: {backend: rust, frontend: vue, database: postgres}
repos:
  decision_logs: git@github.com:org/acme_decision_logs.git
  backend:       git@github.com:org/acme_backend.git
  frontend:      git@github.com:org/acme_frontend.git
  ui_design:     git@github.com:org/acme_ui_ux.git
ports:
  range: "18100-18199"          # default per-project range; k3s NodePorts: 30000-32767
  prototype_http: 18100
  api: 18101
deploy:
  dev:
    ssh_host: dev.example.internal
    ssh_user: deploy
    ssh_port: 22
    kube_context: dev
  prod:
    ssh_host: prod.example.internal
    ssh_user: deploy
    ssh_port: 22
    kube_context: prod
    approval: human
```

Secrets never go in this file; they live in `.omni-local/`.

---

## 5. Environments: base VM and project containers

### 5.1 VM placement: Proxmox default, local VM optional

**Default: one base Omni VM on Proxmox.** It is always on, snapshot/backup
capable, and reachable through Proxmox plus Tailscale/Cloudflare. It runs
Docker/Podman and hosts one container per project.

**Option: a local hypervisor VM.** KVM/libvirt (`virt-install` + Ubuntu cloud
image) is the lightest scriptable option; `virt-manager`/GNOME Boxes for a GUI,
VirtualBox/VMware if preferred. The guest baseline is identical. The host must
stay powered and awake; remote access via Tailscale/Cloudflare works the same.

**Hard isolation option:** `omni-init --vm-per-project` creates a separate VM
instead of a container on the base VM. Default remains one base VM + project
containers.

### 5.2 Base VM baseline

- Ubuntu LTS, 4–8 vCPU, 16–32 GB RAM, 100+ GB disk.
- Dedicated `builder` user; SSH key only; no root login; UFW.
- Docker or rootless Podman; git; language toolchains.
- Stage 1: OpenCode + Omni installed globally (42 agents, 21 skills; provider
  config; model catalog).
- Snapshot after provisioning and before autonomous runs.

### 5.3 Project container

- One container per project; the project directory (with all four repos,
  `.omni/`, `.omni-local/`, `.opencode/`, `.worktrees/`) is mounted at
  `/workspace`.
- No Docker socket; no host home; no privileged mode; non-root; read-only root;
  resource limits; egress allowlist; metadata/LAN blocked.
- The project container is the "full freedom" sandbox for the agent.

### 5.4 Isolation levels

| Level | Boundary | Use |
|---|---|---|
| Container on host | Shared kernel | Trusted repos, local experiments |
| Container in base VM | VM kernel + container | Default multi-project factory |
| VM per project | Hypervisor | `--vm-per-project` hard isolation |
| gVisor/Kata/Firecracker | User-space kernel / microVM | Untrusted generated code |

---

## 6. Project bootstrap (`omni-init`)

`omni-init` is a **global command installed with Omni**; no dedicated bootstrap
repository is needed. It runs on the **operator machine**, asks the questions
once, validates the answers, creates/uses the base VM, and bootstraps the
project over SSH.

### 6.1 Questions asked once

- product name and one-line purpose;
- stack: backend / frontend / database;
- four repository SSH URLs (`decision_logs`, `backend`, `frontend`, `ui_ux`) —
  the owner creates the private repositories and enables protection first;
- VM provider: Proxmox (default) or local hypervisor; Proxmox API token or
  SSH fallback; local KVM/libvirt connection;
- VM resources and project container name;
- model providers and T1/T2/T3 choices;
- model API keys (Kimi, Zen, MiMo) and GitHub fine-grained PAT;
- existing deploy SSH keys and dev/prod targets (host, user, port, kube context);
- reserved port range / prototype ports;
- remote-access choice (Tailscale or Cloudflare) — the operator configures the
  service; `omni-init` prints the steps;
- the execution-ready document path in `decision_logs`.

### 6.2 Validation before agents start

`omni-init` refuses to continue if any required item is missing or invalid:

- the four repos exist, are reachable with the PAT/keys, and have `develop`;
- model API keys work (a minimal provider check) and provider/model IDs exist;
- the GitHub PAT is scoped to the four repos (no admin/org token);
- SSH deploy keys exist in `.omni-local/ssh/`, are mode 600, and the dev/prod
  targets accept them;
- Proxmox API token (or SSH fallback) works;
- `.omni-local/` is untracked and outside the four repositories;
- reserved ports are free on the base VM/cluster;
- the execution-ready document exists, has no `Open Questions`, and contains
  requirements, ACs, ADRs, test commands, and deployment/rollback notes;
- execution-ready decisions are complete enough for the build; the owner then
  says **"go"**.

### 6.3 Existing SSH keys and deploy access

- The operator copies **existing** private keys into `.omni-local/ssh/`; the
  script does not generate keys.
- The script validates the matching `.pub` and, where it already has SSH access
  to the dev/prod host, installs the public key in `authorized_keys`.
- For GitHub, the fine-grained PAT handles clone/push/PR; deploy keys are
  optional (human-added, or via a GitHub App later).
- The script reports any target it cannot reach; a missing deploy key stops the
  bootstrap until the operator installs it.

### 6.4 `.omni-local/` contract

Inside the project root (sibling of the four repos), never committed:

```
.omni-local/
├── env          # KIMI_API_KEY, OPENCODE_ZEN_API_KEY, XIAOMI_MIMO_API_KEY,
│                # GITHUB_TOKEN, PROXMOX_VE_ENDPOINT, PROXMOX_VE_API_TOKEN,
│                # deploy tokens, notification tokens (if used)
└── ssh/         # existing deploy keys (id_*, .pub), mode 600
```

- directory `700`; files `600`; owner-only.
- If the project root is a git repository, `.omni-local/` is in
  `.git/info/exclude` and `.gitignore` (defense-in-depth); the script refuses
  if any file is tracked.
- Never in the four product repos, cloud-init, logs, argv, or prompts.
- Backups and VM snapshots contain `.omni-local/`; protect them (OS disk
  encryption, restricted access) and rotate/remove keys at project end.
- “Non-traceable” means **not tracked by git / not in history or remote**; it
  still exists on disk and in backups. An external encrypted vault is optional
  via `--secrets-dir` for higher-security setups, but in-clone is the default.

### 6.5 "Go" and no-questions execution

1. Omni (or the owner) prepares requirements, use cases, ADRs, TDD/test plan,
   and the manual-test document in `decision_logs/docs/`.
2. The owner reviews the documents and says **"go"** when there is enough
   information.
3. The approval is recorded in `decision_logs/docs/traceability/activity-log.md`.
4. From that point agents **do not ask questions during the build**; they stop
   only on a blocker (contradiction, missing secret/access, failing test with no
   clear fix, policy conflict, budget/time exceeded, Never-tier action).
5. No formal ready-marker file is required; the owner's "go" is the trigger.
   Optionally `.omni/project.yaml` can record `approved_at`/`approved_by` for
   audit.

---

## 7. Per-project models and authentication

### 7.1 Model realm

- **OpenCode/global (Stage 1):** provider definitions (`kimi-code`, `opencode`,
  `mimo`, ...), model IDs/limits, endpoints, agents, and skills.
- **Project:** `.omni/tiers.json` selects T1/T2/T3; project-local
  `.opencode/agent/*.md` overrides the global agents; `.omni-local/env` holds
  the project's keys; the `omni-open` wrapper exports those keys when launching
  OpenCode in the project. Provider definitions are not duplicated per project.

### 7.2 Important precedence finding

A project `opencode.json` `agent.model` override does **not** beat the agent
file's `model:` line. The agent file wins. Per-project tiers therefore use
**project-local agent files**:

```
<project>/.opencode/agent/*.md
```

### 7.3 Tier file

```json
{
  "t1": "kimi-code/k3.1-pro",
  "t2": "opencode/deepseek-v4.1-flash",
  "t3": "opencode/deepseek-v4.1-flash"
}
```

### 7.4 Agent groups (current Omni)

| Tier | Count | Agents |
|---|---|---|
| T1 | 14 | business-interpreter, use-case-modeler, requirements-writer, solution-architect, data-schema-modeler, api-contract-designer, ui-ux-designer, legacy-python-analyst, legacy-csharp-analyst, sast-scanner, dast-tester, dependency-auditor, pr-validator, privacy-compliance-reviewer |
| T2 | 23 | prioritization-agent, frontend-vue-engineer, frontend-react-engineer, backend-rust-engineer, backend-python-engineer, backend-csharp-engineer, unit-test-generator, schema-extractor, integration-tester, e2e-test-engineer, load-simulator, qa-validator, uat-mimic, accessibility-auditor, pipeline-engineer, infra-engineer, local-env-engineer, rollback-manager, release-manager, data-migration-engineer, logging-strategist, alerting-monitor, technical-writer |
| T3 | 4 | omni-orchestrator, codebase-explorer, traceability-keeper, github-operator |
| Image | 1 | web-image-generator (T2 chat model + Seedream 5.5 image call) |

### 7.5 Helper (planned)

`omni-set-tiers` should:

1. copy/refresh the 42 agents from the VM global install into
   `<project>/.opencode/agent/`;
2. rewrite `model:` for the T1/T2/T3 groups from `.omni/tiers.json`;
3. update `model`/`small_model` in `<project>/opencode.json`;
4. verify with `opencode debug agent`.

The helper validates that every model ID exists in a configured provider and
stops on unknown models. No fallback models.

### 7.6 Current allocation

| Tier | Model | Cost |
|---|---|---|
| T1 | `kimi-code/k3.1-pro` | Kimi Code plan (1M on Pro) |
| T2 | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M |
| T3 | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M |
| Image | `seedream-5.5` (Zen image API) | $0.02 / 1K, $0.035 / 2K |

MiMo and other providers may remain configured for optional projects but are
not part of the current global allocation.

### 7.7 Authentication matrix

| Provider / service | Authentication | Handling |
|---|---|---|
| **Kimi Code** | API key from the Kimi Code Console | `.omni-local/env` -> `KIMI_API_KEY`; no browser login |
| **OpenCode Zen** | API key | `.omni-local/env` -> `OPENCODE_ZEN_API_KEY`; includes DeepSeek and, if used, Claude models |
| **Xiaomi MiMo** | API token | `.omni-local/env` -> `XIAOMI_MIMO_API_KEY` (optional) |
| **GitHub** | Fine-grained PAT scoped to the four repos | `.omni-local/env` -> `GITHUB_TOKEN`; repo creation/visibility/branch protection remain human |
| **Proxmox** | Least-privilege API token (preferred) or root SSH fallback | `.omni-local/env` -> `PROXMOX_VE_ENDPOINT`, `PROXMOX_VE_API_TOKEN`; `omni-init` prefers the API token |
| **Dev / prod deploy** | Existing SSH keys | `.omni-local/ssh/` (mode 600); script validates and installs public keys on targets where it has access |
| **Claude (if ever used)** | OpenCode Zen API key | No Claude Code OAuth/CLI login; Claude via Zen is an Anthropic-model policy exception (ADR required) |
| **Local models** | — | Excluded by the current model policy |

### 7.8 GitHub identity options

| Option | What it is | Use |
|---|---|---|
| **Fine-grained PAT** | User-created token scoped to selected repos (contents, PRs, checks, actions read) | **Chosen now**; simple; works for git clone/push and PR/API |
| Deploy keys | SSH key per repo, write access | Git clone/push only; no PR/API; optional, human-added |
| GitHub App | Bot identity installed on the repos; short-lived installation tokens | Future upgrade for least privilege/audit; not adopted now |

- GitHub only for now (no GitLab/Bitbucket).
- The script can add deploy public keys to GitHub only with an admin-level token;
  avoid that. Use the PAT for repo operations and have the owner add deploy keys
  if ever needed.
- For dev/prod targets the script installs public keys in `authorized_keys` when
  it already has SSH access.

### 7.9 Policy note

- The current model allocation policy excludes Anthropic and local runtimes.
  Claude via OpenCode Zen is still an Anthropic model: using it requires an
  explicit ADR/policy change. Local models remain excluded for now.
- Kimi, DeepSeek via Zen, and MiMo are allowed under the current Chinese-cloud
  allocation.

---

## 8. Execution-ready documents, no-questions build, and gates

### 8.1 Execution-ready documents in `decision_logs`

- Omni prepares the requirements, use cases, ADRs, test plan/TDD, and
  manual-test document in `decision_logs/docs/` (Markdown).
- The owner reviews the documents and says **"go"** when there is enough
  information. No formal ready-marker file is required; the approval is recorded
  in `decision_logs/docs/traceability/activity-log.md`.
- The execution-ready specification (for example
  `decision_logs/docs/execution/<feature>.md`) contains: goal, scope/non-goals,
  requirements with IDs and Given/When/Then ACs, accepted ADRs, data/API/UI
  contracts, test commands, environment and deploy targets, rollback notes,
  definition of done, and **no Open Questions**.
- `omni-init`/preflight validates that the infrastructure, secrets, ports, and
  deploy targets are present; agents do not start until the owner says "go".

### 8.2 No-questions execution

- After "go", agents do not ask questions during the build.
- They stop only on a blocker: contradiction in the specification, missing
  secret/access, failing test with no clear fix, policy conflict, budget/time
  exceeded, or a Never-tier action.
- **Sandbox permissions:** inside the disposable project container the project
  permission profile sets build/test/package/deploy commands to `allow`, so the
  agent does not block on `ask`. The `deny`/Never-tier rules remain
  (force-push, `rm -rf` of host paths, repo create/delete, sudo, etc.). The host
  config stays conservative.
- "No questions" is not "no human gates": see 8.3.

### 8.3 Human gates

- **Manual test:** the agent prepares the manual-test document and stops for the
  owner's approval.
- **Develop:** after CI/tests and manual-test approval, auto-merge to `develop`
  is allowed (merge commit only).
- **`main` and production deploy:** human approval and human-run release/deploy
  commands.
- **Repository creation, visibility, branch protection:** human only.
- **Secrets changes:** operator only.

### 8.4 Gates

| Gate | Purpose | Lead agents |
|---|---|---|
| G1–G3 | business context, use cases, prioritization | business-interpreter, use-case-modeler, prioritization-agent |
| G4 | requirements, privacy | requirements-writer, privacy-compliance-reviewer |
| G5–G6 | architecture, data, API, UX | solution-architect, data-schema-modeler, api-contract-designer, ui-ux-designer |
| G7 | implementation | backend-*, frontend-*, data-migration-engineer |
| G8 | tests and validation | unit-test-generator, integration-tester, e2e-test-engineer, load-simulator, qa-validator, uat-mimic, accessibility-auditor |
| G9 | security | sast-scanner, dast-tester, dependency-auditor |
| G10 | PR gate | pr-validator, github-operator |
| G11 | governance | traceability-keeper, technical-writer |
| G12 | release | release-manager, rollback-manager, pipeline-engineer |

Rules:

- One writer per repository/file at a time; parallelize across repositories.
- Maximum 5 concurrent agents.
- Worktrees under the project `worktrees.root`.
- Local-first: local environment up, per-iteration test database migrated,
  automated tests green, manual-test document ready before a candidate PR.
- PR loop: feature branch -> PR to `develop` -> `pr-validator` (max 3 loops) ->
  merge commit after the owner approves the manual test.
- Merge to `develop` is automatic after CI/tests and manual-test approval; merge
  to `main` and production deploy remain human.
- Release/deploy commands are the owner's responsibility.
- ADRs are recorded before a gate closes.

---

## 9. Monitoring, completeness, and notifications

### 9.1 Current capabilities

- **OpenCode:** TUI, `opencode session list`, `opencode stats`,
  `opencode web`/`serve`, `opencode export`; per-session, not per-project
  portfolio.
- **Omni:** `decision_logs/docs/traceability/activity-log.md`, RTM, QA reports,
  release notes.
- **GitHub:** `gh pr list`, `gh pr checks`, `gh run list`.
- **Infrastructure:** Proxmox UI/`qm`, `docker ps/stats`, `systemctl`,
  `journalctl`.
- **No built-in multi-project dashboard or completion notifier.**

### 9.2 Control plane (`omni-control`, planned)

A small service on the VM, outside project containers.

**Task ledger (SQLite, one database):**

```sql
projects(id, slug, name, path, tiers_json, status, updated_at)
tasks(id, project_id, title, status, phase, gate, agent, branch, pr_url,
      started_at, finished_at, cost_usd, heartbeat_at, error)
events(id, task_id, ts, level, type, message, payload)
```

**CLI (bash/fish):**

```bash
omni-task start  --project acme --title "REQ-021 export endpoint"
omni-task update <id> --status running --phase G7 --gate local
omni-task finish <id> --status done --pr https://github.com/.../pull/42 --cost 1.23
omni-task block  <id> --reason "waiting for manual test approval"

omni-run --project acme --title "REQ-021 export endpoint" -- \
  opencode run --agent omni-orchestrator --dir /workspace/acme "..."

omni-status            # table of projects/tasks/status/gate/cost/heartbeat
omni-watch             # watch -n 5 omni-status
omni-logs <task-id>    # events + OpenCode session link
```

**Web dashboard (read-only):**

- `/` project cards: status, active tasks, blocked tasks, last heartbeat, cost.
- `/p/<slug>` task list and gate/completeness checklist.
- `/t/<id>` events, PR link, test status, manual-test state, session link.
- `/health` for uptime checks.
- Access only through Tailscale or Cloudflare Access; no secrets in the UI.

**Completeness fields per project:**

- requirements with ACs; ADRs; RTM coverage; test counts;
- security findings; manual-test status; release notes;
- open questions; blocked tasks; last activity;
- per-task done-when and gate.

### 9.3 Notifications

Notify on:

- task started, done, blocked, failed;
- PR opened, CI failed, manual test ready;
- cost threshold (for example 80% of the project budget);
- stale heartbeat (no update for 15 minutes);
- VM/container down, backup failed, disk above 80%.

Channels: **ntfy** (self-hosted), Gotify, Telegram, Discord/Slack webhook,
email. Use environment variable names only; never put tokens in the repository.
Example:

```bash
curl -fsS -H "Authorization: Bearer $NTFY_TOKEN" \
  -d "acme: REQ-021 done - https://github.com/.../pull/42" \
  "$NTFY_URL/$NTFY_TOPIC"
```

### 9.4 Infrastructure observability

- **Uptime Kuma** for SSH/web/health endpoints.
- **Netdata** (simple) or Prometheus + node_exporter + cAdvisor + Grafana.
- **Loki** or container logs for application logs; `journalctl` for services.
- Proxmox alerts for VM disk/CPU/RAM; snapshot/backup failures.
- Disk capacity alert at 80%; the project VM should never reach 100%.

### 9.5 Interim (before the control plane exists)

- `opencode session list`/`stats` and `opencode web` per project.
- `gh pr list`/`gh pr checks` for PRs.
- `tmux` sessions per project with descriptive names.
- A fish/bash `omni-status` script that scans project directories, git status,
  open PRs, and recent activity-log entries.
- ntfy/Gotify notifications from task wrappers.

---

## 10. Remote access (operator-configured)

Remote access is set up by the **operator**, not automated by Omni. `omni-init`
prints the exact steps and verifies the connection once configured; it does not
create Tailscale/Cloudflare accounts or store their tokens.

### 10.1 Tailscale (recommended)

- Install Tailscale on the VM and the laptop.
- `tailscale up --ssh` on the VM.
- `ssh builder@<tailscale-name>`; run `opencode` inside `tmux`.
- No public ports; NAT is not a blocker.
- Optional `tailscale serve` for a web dashboard bound to localhost.

### 10.2 Cloudflare Tunnel + Access (optional)

- `cloudflared` on the VM; outbound-only tunnel; no port forwarding.
- Ingress examples:

```yaml
tunnel: <tunnel-id>
credentials-file: /etc/cloudflared/<tunnel-id>.json
ingress:
  - hostname: omni-ssh.example.com
    service: ssh://localhost:22
  - hostname: omni-web.example.com
    service: http://localhost:4096
  - service: http_status:404
```

- Protect both hostnames with Cloudflare Access (SSO/MFA).
- SSH client:

```sshconfig
Host omni-vm
  HostName omni-ssh.example.com
  User builder
  ProxyCommand cloudflared access ssh --hostname %h
```

### 10.3 Rules

- Key-only SSH; no passwords; UFW; fail2ban.
- MFA/SSO on any browser-facing endpoint.
- Keep OpenCode bound to `127.0.0.1`; expose through Tailscale/Cloudflare only.
- Proxmox UI on LAN/VPN only — never expose `:8006`.

---

## 11. Project bootstrap and provisioning (first slice implemented; full VM/container provisioning planned)

Goal: one global command, `omni-init`, creates/uses the base Omni VM, creates
the project container (or VM), and bootstraps the project.

**First slice implemented:** `omni-init` + `omni-set-tiers` run on a ready base
VM (`--skip-vm`). They validate answers, `.omni-local/` secrets and existing SSH
keys, ports, and execution-ready documents, then scaffold `.omni/`, permissions,
project-local tiered agents, and optionally clone the four repos. VM creation,
project containers, `--vm-per-project`, public-key installation, persistent VM
environment, `omni-open`, remote-access instructions, and `omni-control` are
planned.

### 11.1 One script: `omni-init`

`omni-init` is installed globally with Omni; there is **no dedicated bootstrap
repository**. It runs on the operator machine and is a dry-run unless `--apply`
is passed.

```bash
# Current first slice on a ready base VM:
omni-init /path/to/project --answers answers.json --skip-vm --dry-run
omni-init /path/to/project --answers answers.json --skip-vm --apply

# Refresh/verify project-local agents and per-project tiers:
omni-set-tiers /path/to/project --check

# Design targets once provisioning lands:
omni-init --provider proxmox --project <product> --dry-run
omni-init --provider local   --project <product> --dry-run
# optional hard isolation (planned):
omni-init --provider proxmox --vm-per-project --project <product>
```

It asks the questions in section 6.1 once (or reads `--answers`), validates the
items in section 6.2, and refuses to start agents if anything is missing.

### 11.2 Inputs

- project answers (product, stack, four repo SSH URLs, provider, ports, deploy
  targets, tiers, docs);
- **existing** deploy SSH keys (the operator places them in the VM's
  `.omni-local/ssh/`; the script does not generate keys);
- `GITHUB_TOKEN` fine-grained PAT scoped to the four repos;
- model keys: `KIMI_API_KEY`, `OPENCODE_ZEN_API_KEY`, optional
  `XIAOMI_MIMO_API_KEY`;
- Proxmox least-privilege API token (`PROXMOX_VE_ENDPOINT`,
  `PROXMOX_VE_API_TOKEN`), or root SSH fallback; local VM connection details;
- execution-ready documents in `decision_logs` and the owner's "go".

### 11.3 Steps

**First slice status:** step 1 and the project-file parts of step 5 are
implemented; steps 2–4, key installation/persistent environment in step 6, and
steps 7–10 remain planned. Ports are bind-checked (not yet reserved in a shared
ledger), and repository cloning is optional via `--skip-repos`.

1. Validate the answers, secrets, keys, ports, repositories, deploy targets, and
   execution-ready documents (no Open Questions).
2. Create the base Omni VM if missing (Proxmox default; local KVM/libvirt option),
   or create a dedicated VM when `--vm-per-project` is set.
3. Install Docker/Podman, OpenCode, Omni, and toolchains; install scoped model
   provider config.
4. Create the project container (default) or project VM; create the project
   directory and clone the four repositories inside it.
5. Write `.omni/project.yaml`, `.omni/orchestrator.config.json`,
   `.omni/tiers.json`, project-local `.opencode/agent/`, and `.worktrees/`.
6. Validate `.omni-local/` (existing keys, mode 700/600, untracked, outside the
   four repos); install public keys on dev/prod targets where access exists;
   configure persistent VM environment (non-secret) and the `omni-open` wrapper
   that exports `.omni-local/env` to OpenCode.
7. Reserve the project's port range (default `18100-18199`; k3s NodePorts
   `30000-32767`), record it in `.omni/project.yaml`, and verify no conflict.
8. Configure deployment targets (dev and prod) and the manual CI/CD/k3s context.
9. Verify repositories, model providers, `opencode debug agent`, git status, SSH
   to dev/prod, ports, and snapshot the VM/base container.
10. Print the remote-access steps, the `decision_logs` review step, and the
    "go" instruction. No provider OAuth login is needed for Kimi/Zen/MiMo;
    Claude, if used, is accessed through Zen.

### 11.4 `.omni-local/` (in-clone at project root)

```
<project>/.omni-local/        # sibling of the four repos, never tracked
├── env                        # model keys, GitHub PAT, Proxmox token, deploy tokens
└── ssh/                       # existing deploy keys (private + .pub), mode 600
```

- directory `700`, files `600`, owner-only;
- if the project root itself is a git repository, add `.omni-local/` to
  `.git/info/exclude` and `.gitignore`; the script refuses tracked files;
- never inside `backend/`, `frontend/`, `decision_logs/`, or `ui_ux/`;
- never in git history, cloud-init, logs, argv, or prompts;
- backups and VM snapshots contain it: protect them; rotate/remove at project
  end; an external encrypted vault is optional via `--secrets-dir`;
- the script does **not** generate SSH keys: the operator provides existing
  keys; installing public keys on reachable dev/prod targets is part of the
  planned provisioning slice (the first slice validates the existing pairs).

### 11.5 GitHub identity

- **Fine-grained PAT now**, scoped to the four repos (contents, PRs, checks,
  actions read). No admin/org token. Stored in `.omni-local/env`.
- GitHub App is a future upgrade; deploy keys are optional git-only and are
  human-added (or added by an App).
- Repository creation, visibility, and branch protection remain human-only.
- GitHub is the only code-repo service supported for now.

### 11.6 Deployment, ports, and persistent environment

- `.omni/project.yaml` records dev and prod targets (host, user, port, kube
  context, CI/CD trigger), non-secret.
- Existing SSH keys in `.omni-local/ssh/` authenticate dev/prod deployment.
- `omni-init` configures the VM's persistent non-secret environment (kube
  context, paths, CI variables) and a launcher/wrapper for OpenCode that loads
  `.omni-local/env`; secrets stay in `.omni-local/`.
- Omni can trigger the same manual CI/CD/k3s deployment when asked; production
  deployment remains human-triggered.
- Per-project port ranges are reserved and checked (default `18100-18199`; k3s
  NodePorts `30000-32767`); health URLs go in the project registry/local env.

### 11.7 Rules

- `--dry-run` first; explicit approval for apply; idempotent.
- Secrets never in cloud-init, the spec, git, logs, or argv; post-boot injection
  from `.omni-local/`.
- Refuse missing/world-readable/tracked secrets, missing keys, missing repo,
  missing deploy access, or an execution-ready document with Open Questions.
- No Claude Code OAuth login; Claude, if used, is via OpenCode Zen.
- Snapshot after provisioning and before autonomous runs.
- Proxmox API token is preferred; root SSH is a fallback. Local VM uses
  KVM/libvirt (`virt-install` + cloud image).
- First slice implemented: `scripts/omni-init.py` and
  `scripts/omni-set-tiers.py` (project bootstrap on a ready base VM, with
  `--skip-vm`); VM/container provisioning and the remaining provisioning steps
  are still planned.

---

## 12. Security model

| Area | Rule |
|---|---|
| Isolation | One container per project inside the base VM; no host home, no Docker socket, no `--privileged` |
| Secrets | `.omni-local/` at project root (sibling of the four repos), mode 700/600, untracked; `.git/info/exclude` if the project root is a git repo; never in repos/git/logs/cloud-init/argv; backups/snapshots contain it — protect and rotate |
| Provider auth | Kimi/Zen/MiMo API keys from `.omni-local/env`; GitHub fine-grained PAT scoped to the four repos; Proxmox least-privilege API token preferred (SSH fallback); existing deploy SSH keys in `.omni-local/ssh/`; Claude only via Zen; local models excluded |
| Sandbox permissions | Build/test/package/deploy commands allowed inside the project container; `deny`/Never-tier list remains; host config stays conservative |
| Network | Egress allowlist; block LAN, metadata, Proxmox API; no host network |
| Remote | Tailscale or Cloudflare Access configured by the operator; MFA/SSO; no public Proxmox/OpenCode |
| GitHub | Scoped PAT; repo creation/visibility/branch protection human; PR-only; no force-push |
| Human gates | Manual-test approval; develop auto-merge after; `main`/production deploy human; repo create/delete; secrets changes |
| Resources | CPU/RAM/pids/disk limits; time/token/cost budgets; kill switch |
| Supply chain | Pinned images, lockfiles, dependency audit, no `curl | bash` in loops |
| Prompt injection | Treat repository/issue content as untrusted; limit egress/secrets |
| Recovery | VM snapshots, backups, reproducible images, restore drill |

---

## 13. Operations runbooks

### Bootstrap a new project

1. Owner creates the four private GitHub repositories and branch protection.
2. Operator provides existing SSH keys in `.omni-local/ssh/` and the API keys,
   PAT, and Proxmox token in `.omni-local/env` when prompted/validated.
3. `omni-init --provider proxmox --project <product> --dry-run`, review, then
   apply. Use `--provider local` for a local KVM/libvirt VM.
4. Review the documents in `decision_logs`; say **"go"** when ready.

### Daily

- Check `omni-status` and the dashboard; clear blocked tasks.
- Check PR/CI status and notifications.
- Check disk, CPU, RAM, container health.
- Review cost against the project budget.

### Start an autonomous batch

1. Confirm the owner said "go" and the execution-ready docs have no Open
   Questions.
2. Ensure the project container is healthy and the workspace is clean.
3. Snapshot the VM.
4. Start the task queue/supervisor with a maximum runtime and budget.
5. Watch `omni-status` and notifications.
6. Stop on manual-test approval, blocked/failed, or budget/time exhaustion; do
   not retry indefinitely.

### Deploy

- Dev: Omni may trigger the manual CI/CD/k3s deployment when asked; verify the
  dev target and health endpoints.
- Prod: human-triggered only; Omni prepares the release/rollback notes and
  waits for explicit approval.
- Persistent VM env (kube context, paths, CI variables) is configured by
  `omni-init`; secrets stay in `.omni-local/`.

### Update tiers

1. Edit `<project>/.omni/tiers.json`.
2. Run `omni-set-tiers` (or regenerate project-local agents).
3. Verify `opencode debug agent` for one agent per tier.
4. Record the change in the activity journal.

### Update Omni

1. Pull the new Omni version in the global install.
2. Refresh project-local agents with the new content while preserving tiers.
3. Re-run policy/CI checks.
4. Snapshot before the next batch.

### Backup and restore

- Proxmox snapshot before risky runs; VM backups on a schedule.
- `decision_logs` and code are pushed to GitHub; local snapshots are not the
  only copy.
- Test a restore quarterly.

### Release

- Release branch, changelog, release notes; human approval for `main`.
- Deploy/rollback execution stays with the owner.

---

## 14. Acceptance criteria

- [ ] A base Omni VM exists (Proxmox default, or local VM option) with
      OpenCode + Omni installed globally.
- [ ] `omni-init` asks the required questions and validates every item; it
      refuses to continue when something is missing.
- [ ] Four private repositories are cloned inside the project directory; there
      is one environment (container or VM) per project, never per repository.
- [ ] `.omni-local/` sits at the project root, outside the four repos, mode
      700/600, untracked; existing SSH keys were provided by the operator (no
      generated keys).
- [ ] GitHub is authenticated with a fine-grained PAT scoped to the four repos;
      repo creation, visibility, and branch protection remain human.
- [ ] Proxmox API token works (or the documented SSH fallback is used); local
      VM uses KVM/libvirt.
- [ ] `.omni/project.yaml`, registry, and `tiers.json` are written;
      `opencode debug agent` shows the project T1/T2/T3 models; Kimi/Zen/MiMo
      keys are verified; Claude is only via Zen; local models excluded.
- [ ] Reserved ports are free and recorded; dev/prod deploy targets are
      validated; existing SSH public keys are installed where access exists;
      persistent VM environment is configured.
- [ ] Execution-ready documents in `decision_logs` have no Open Questions; the
      owner says "go"; no questions are asked during the build.
- [ ] Manual-test approval stops the build; after approval, merge to `develop`
      (merge commit) is automatic; `main` and production deploy remain human.
- [ ] Inside the sandbox, build/test commands are `allow`; the Never-tier list
      remains; the host permission config stays conservative.
- [ ] A VM snapshot/restore is tested.
- [ ] No secret appears in the repositories, git history, logs, cloud-init, or
      argv; no release/tag/main merge happens without explicit human approval.

---

## 15. Current vs planned

| Capability | Status |
|---|---|
| 42 agents, 21 skills | Current |
| Four-repo registry and orchestrator flow | Current |
| Per-project tiers via project-local agents | Current — `scripts/omni-set-tiers.py` |
| Kimi T1 / DeepSeek T2/T3 / Seedream image agent | Current |
| Kimi/Zen/MiMo API keys | Current |
| Claude via Zen (no Claude Code OAuth) | Design; policy exception if used |
| Local models | Excluded |
| Base Omni VM + project containers | Design; `omni-init` first slice bootstraps on ready base VM; VM/container provisioning planned |
| Local VM (KVM/libvirt) option | Design |
| Proxmox API token / SSH fallback | Proxmox SSH works; API token pending |
| In-clone `.omni-local/` with existing SSH keys | First slice validates modes, existing keys, untracked files, and git exclusion; target key installation planned |
| GitHub fine-grained PAT | Current/manual; `--check-network` validates |
| Execution-ready docs + "go" + no-questions | First slice validates docs/Open Questions; "go" is the owner workflow |
| Ports, deploy targets, persistent VM env | Partial — ports and deploy targets validated/written; persistent VM env planned |
| Remote access (Tailscale/Cloudflare) | Design; operator-configured; printed instructions planned |
| Control plane task ledger/dashboard/notifications | Planned |
| One-command `omni-init` | First slice implemented (project bootstrap on ready base VM); full provisioning planned |
| Automated completeness dashboard | Planned |

---

## Appendix A — Registry example

```json
{
  "$schema": "./repo-registry.schema.json",
  "projects": {
    "acme": {
      "clone_base_path": "~/workspace/acme",
      "stack_selection_mode": "auto_from_registry",
      "stack": { "backend": "rust", "frontend": "vue", "database": "postgres" },
      "repos": {
        "decision_logs": {
          "ssh_url": "git@github.com:org/acme_decision_logs.git",
          "local_path": "~/workspace/acme/decision_logs",
          "purpose": "requirements, ADRs, RTM, QA, release notes"
        },
        "backend": {
          "ssh_url": "git@github.com:org/acme_backend.git",
          "local_path": "~/workspace/acme/backend",
          "purpose": "API and database"
        },
        "frontend": {
          "ssh_url": "git@github.com:org/acme_frontend.git",
          "local_path": "~/workspace/acme/frontend",
          "purpose": "web application"
        },
        "ui_design": {
          "ssh_url": "git@github.com:org/acme_ui_ux.git",
          "local_path": "~/workspace/acme/ui_ux",
          "purpose": "wireframes, UX, design tokens"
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
      },
      "worktrees": { "root": "~/workspace/acme/.worktrees" }
    }
  }
}
```

## Appendix B — `tiers.json`

```json
{
  "t1": "kimi-code/k3.1-pro",
  "t2": "opencode/deepseek-v4.1-flash",
  "t3": "opencode/deepseek-v4.1-flash"
}
```

## Appendix C — Container posture

```bash
docker run --rm -it \
  --name omni-acme \
  --user 1000:1000 \
  --read-only --tmpfs /tmp:rw,size=2g \
  --cap-drop=ALL --security-opt=no-new-privileges \
  --pids-limit=512 --memory=8g --cpus=4 \
  --mount type=bind,src=/home/builder/workspace/acme,dst=/workspace,rw \
  --network omni-egress \
  --env-file /home/builder/workspace/acme/.omni-local/env \
  omni-builder:latest
```

The project root (including `.omni-local/`) is mounted at `/workspace`; no host
home is mounted. The `omni-open` wrapper also loads `.omni-local/env` for the
agent process.

## Appendix D — Remote access

Remote access is configured by the operator; `omni-init` prints these steps and
verifies the connection. No remote-access tokens are required in `.omni-local/`
by default.

Tailscale:

```bash
tailscale up --ssh
ssh builder@omni-sandbox
tmux new -s acme
opencode
```

Cloudflare Tunnel: see section 10.2. Protect with Access; no public Proxmox.

## Appendix E — systemd unit (supervisor)

```ini
[Unit]
Description=Omni task supervisor
After=network-online.target

[Service]
Type=simple
User=builder
WorkingDirectory=/workspace
ExecStart=/usr/local/bin/omni-run-queue --project acme
Restart=on-failure
RestartSec=10
StartLimitBurst=3
RuntimeMaxSec=12h
TimeoutStopSec=60

[Install]
WantedBy=multi-user.target
```

The queue script must stop on done/blocked and never retry forever.

## Appendix F — Notification examples

ntfy:

```bash
curl -fsS -H "Authorization: Bearer $NTFY_TOKEN" \
  -d "acme: task done - PR https://github.com/..." \
  "$NTFY_URL/$NTFY_TOPIC"
```

Discord/Slack/Telegram: use a webhook/token from the secret store; send the
project, task, status, PR link, and cost. No secrets in messages.

## Appendix G — Troubleshooting

| Symptom | Check |
|---|---|
| Agent cannot write | Disk full (`df -h`), container read-only, permissions |
| Model not found | Provider config, model ID, env var name (not value) |
| Kimi 401/403 | `KIMI_API_KEY` loaded in the process; restart from fish; plan tier |
| OpenCode doesn't see project agents | Run from project root; `.opencode/agent` exists |
| Git ref/lock failures | Disk full, stale `.git/config.lock`, concurrent git process |
| No notifications | Control-plane service, webhook token, network egress |
| VM unreachable | Tailscale status, Cloudflare tunnel, VM power, firewall |
| Stale task | `omni-status` heartbeat, logs, kill/restart the task |

---

## Appendix H — Disk and capacity rule

Git cannot create refs or worktrees when the filesystem is full. Keep at least
10–15% free on the VM and on any host filesystem that holds repositories,
worktrees, snapshots, or model caches. Alert at 80% and stop autonomous runs at
90%. A full disk is a hard failure, not a warning.

## Appendix I — `.omni-local/` template

Location: `<project>/.omni-local/` — project root, sibling of the four repos.
Never tracked. Directory `700`; files `600`; if the project root is a git
repository add `.omni-local/` to `.git/info/exclude` (and `.gitignore` as
defense-in-depth).

```
.omni-local/
├── env                        # model keys, GitHub PAT, Proxmox token, deploy tokens
└── ssh/                       # EXISTING deploy keys (id_*, .pub), mode 600
```

`env` names only:

```dotenv
# Model providers (policy-approved; Claude, if used, via Zen below)
KIMI_API_KEY=<from the operator's key store>
OPENCODE_ZEN_API_KEY=<from the operator's key store>
XIAOMI_MIMO_API_KEY=<from the operator's key store>     # optional

# GitHub: fine-grained PAT scoped to the four repos (never org admin)
GITHUB_TOKEN=<from the operator's key store>

# Proxmox: least-privilege API token (preferred); SSH fallback does not use this
PROXMOX_VE_ENDPOINT=<from the operator's key store>
PROXMOX_VE_API_TOKEN=<from the operator's key store>

# Optional notification tokens
NTFY_URL=<from the operator's key store>
NTFY_TOPIC=<from the operator's key store>
NTFY_TOKEN=<from the operator's key store>
```

```gitignore
# defense-in-depth; only if the project root is a git repository
.omni-local/
```

Rules:

- The operator copies **existing** SSH keys into `.omni-local/ssh/`; the script
  does not generate keys. Matching public keys are installed on reachable
  dev/prod targets by the script.
- No Claude Code OAuth tokens: Claude, if used, is accessed through
  `OPENCODE_ZEN_API_KEY` (and is an Anthropic-model policy exception).
- No values are committed; never paste secrets into the repository, prompts,
  logs, cloud-init, or command-line arguments.
- Backups and VM snapshots contain `.omni-local/`: protect them (disk
  encryption, restricted access), and rotate/remove keys at project end.
- Remote access (Tailscale/Cloudflare) is configured by the operator; no tokens
  are required in `.omni-local/` by default.

