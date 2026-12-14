# Omni Multi-Project Operating Model

**Status:** Draft v0.1 — 2026-12-11  
**Applies to:** Omni `v0.5.0` development (develop `6bc78dd`), 42 agents, 21 skills  
**Audience:** product owner/operator, Omni orchestrator, specialist agents

This document describes how to run Omni as a multi-project software factory on a
single VM: four repositories per product, per-project model tiers, sandboxed
execution, remote access, and monitoring/completeness reporting.

It separates **current capabilities** from **planned control-plane features**.

---

## 1. Summary

- A **project** is the unit of work, not a repository.
- Each project has four repositories: `decision_logs`, `backend`, `frontend`,
  `ui_design` (the UI/UX repository may be named `ui_ux`).
- One **environment per project**: a container inside a Proxmox VM. All four
  repositories live in that container. No environment or VM per repository.
- T1/T2/T3 models are selected **per project** through project-local agent files;
  there are no fallback models.
- The VM is the security boundary; containers isolate projects and tasks.
- A control plane records tasks, status, cost, PRs, and gates, exposes a
  read-only web dashboard and a CLI, and sends notifications.
- Human gates remain: manual-test approval, merge to `develop`, merge to `main`,
  production deploy, repository creation/deletion, secrets.

---

## 2. Principles

1. **Project-scoped, repo-aware.** The orchestrator reads
   `.omni/orchestrator.config.json`; agents only touch registered repositories.
2. **One environment per project.** All four repositories share a container (or
   VM) so cross-repo work is possible. Never one environment per repository.
3. **Full freedom inside the sandbox.** The agent may install dependencies, edit,
   run tests, commit, and push feature branches inside the sandbox. The host,
   secrets, `main`, and deployment stay outside.
4. **No silent model substitution.** Each tier has exactly one model. If a model
   or provider is unavailable, stop and report.
5. **Evidence first.** ADRs, RTM entries, tests, PRs, and manual-test documents
   are the completion record. Files are the memory.
6. **Secrets are environment variables only.** Never commit, print, or place
   secrets in prompts, logs, cloud-init, or documentation.
7. **Human gates are explicit.** The agent stops at approval points rather than
   guessing.
8. **Bounded autonomy.** Every task has a done-when, time budget, token/cost
   budget, retry limit, and kill switch. "Non-stop" means sequential tasks, not
   one unbounded session.

---

## 3. Architecture

```
Proxmox host
└── omni-sandbox VM (Docker host, snapshots, Tailscale)
    ├── container: project-a
    │   ├── /workspace/decision_logs
    │   ├── /workspace/backend
    │   ├── /workspace/frontend
    │   ├── /workspace/ui_ux
    │   ├── /workspace/.omni/orchestrator.config.json
    │   └── /workspace/.opencode/agent/   (per-project tiers)
    ├── container: project-b
    ├── omni-control (task ledger, dashboard, notifications)
    └── observability (Uptime Kuma, Netdata/Grafana optional)
```

Remote access:

```
laptop ── Tailscale / Cloudflare Access ──> VM (SSH, OpenCode TUI/web)
```

---

## 4. Repository model

| Repository | Registry role | Contents |
|---|---|---|
| `decision_logs` | `decision_logs` | requirements/SRS, ADRs, RTM, QA reports, manual tests, release notes, activity log |
| `backend` | `backend` | API/services, database migrations, backend tests |
| `frontend` | `frontend` | web application, frontend tests |
| `ui_ux` | `ui_design` | wires, UX flows, design tokens, accessibility specs, prototypes |

The registry role remains `ui_design` for compatibility with the schema and
agents; the GitHub repository can be named `ui_ux`.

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
  qa/
  release-notes/
```

---

## 5. Environments: VM and containers

### 5.1 VM placement: Proxmox default, host VM optional

**Default: a Proxmox VM.** Use it as the Docker host; it is always on, snapshot-
and backup-capable, and reachable through Proxmox plus Tailscale/Cloudflare.
This is the recommended placement for autonomous or 24/7 work.

**Option: a VM on your host computer.** KVM/QEMU (`virt-manager`, GNOME Boxes),
VirtualBox, or VMware all work. The guest baseline is identical. The differences
are operational:

| Placement | Default? | Always on | Remote access | Best for |
|---|---|---|---|---|
| Proxmox VM | **Yes** | Yes | Tailscale/Cloudflare; Proxmox API | Autonomous/24-7 factory |
| Host hypervisor VM | Option | Only while the host is on/awake | Same tunnels; depends on host uptime | Local testing, occasional builds |
| Bare host container | Not recommended for autonomy | Host-dependent | Host-dependent | Trusted, short experiments |

Remote access is **not** fundamentally harder on a host VM: Tailscale or a
Cloudflare Tunnel works from the guest in both cases. The real constraint is the
host staying powered, connected, and not sleeping; a laptop is a poor 24/7 host.
For non-stop work, prefer Proxmox.

Regardless of placement:

- **One VM as the Docker host.**
- **One container per project**; clone all four repositories inside.
- **No container per repository** and **no VM per repository**.
- Optional: one ephemeral container per task for extra isolation.

The provisioning contract uses `provider: proxmox | host`; the same bootstrap
runs after the VM exists.

### 5.2 VM baseline

- Ubuntu LTS, 4–8 vCPU, 16–32 GB RAM, 100+ GB disk.
- Dedicated `builder` user; SSH key only; no root login; UFW.
- Docker or rootless Podman; git; language toolchains; OpenCode; Omni.
- Snapshot after provisioning and before autonomous runs (Proxmox snapshot, or
  the host hypervisor snapshot/checkpoint).

### 5.3 Container hardening

- Non-root user.
- No Docker socket; no `--privileged`; no host network.
- Read-only root filesystem; workspace and ephemeral caches writable.
- `--cap-drop=ALL`, `--security-opt=no-new-privileges`, seccomp/AppArmor.
- CPU/memory/pids/disk limits.
- Egress allowlist: GitHub, model APIs, package registries; block LAN,
  `169.254.169.254`, and Proxmox APIs from project containers.

### 5.4 Isolation levels

| Level | Boundary | Use |
|---|---|---|
| Container on host | Shared kernel | Trusted repos, local experiments |
| Container in VM | VM kernel + container | Default multi-project factory |
| VM per project | Hypervisor | Strong project isolation, independent snapshots |
| gVisor/Kata/Firecracker | User-space kernel / microVM | Untrusted generated code |

---

## 6. Project onboarding (step by step)

### 6.1 Create the GitHub repositories

The owner creates four **private** repositories:

- `<org>/<product>_decision_logs`
- `<org>/<product>_backend`
- `<org>/<product>_frontend`
- `<org>/<product>_ui_ux`

Enable protected branches (`develop`, `main`), PR-only merges, and required CI.
Omni never creates GitHub repositories.

### 6.2 Prepare `decision_logs`

Create the directories in section 4.2 and the first project brief/SRS. This
repository is the product's control repository and the source of truth for
requirements, decisions, QA, and release notes.

### 6.3 Provision the VM

- Provision on **Proxmox (default)** or on a **host hypervisor VM** (option);
  use the same Ubuntu baseline in both cases.
- Set hostname, user `builder`, SSH key, CPU/RAM/disk.
- Install Docker/Podman, git, OpenCode, Omni, and the project toolchains.
- Take a snapshot (`qm snapshot <vmid> post-provision` on Proxmox; the equivalent
  checkpoint on the host hypervisor).
- Install remote access (section 10).

### 6.4 Create the project root

```
~/workspace/<product>/
├── .omni/orchestrator.config.json
├── .opencode/agent/
├── .worktrees/
├── decision_logs/
├── backend/
├── frontend/
└── ui_ux/
```

### 6.5 Clone the repositories

Use a scoped deploy key or fine-grained token per repository. Do not use an
organization-admin token.

### 6.6 Register the project

Write `.omni/orchestrator.config.json` (Appendix A) with:

- clone base path;
- stack (`auto_from_registry` with an explicit stack block, or `always_ask`);
- four repositories and purposes;
- branch strategy;
- GitHub settings;
- local environment;
- worktrees root.

Validate the registry before running agents.

### 6.7 Select per-project tiers

Create `.omni/tiers.json` and the project-local agent copies (section 7).

### 6.8 Inject secrets from the one secrets file

Use exactly **one secrets file**, created by the operator, that is **never
committed to any repository** (section 11.1). The provisioning script reads it
locally, validates its permissions, and injects the required values into the
VM/container runtime environment over SSH.

- Keep the file outside the project worktree (for example
  `~/.config/omni/<product>.secrets`), mode `600`, owner-only.
- Never put it in the spec, cloud-init, the repository, logs, shell history, or
  command-line arguments; only its path is passed to the script.
- The script must refuse a world-readable file, a file inside a git worktree, or
  a file tracked by git.
- Inject into the VM runtime store (fish conf with mode 600, or container env),
  never into the project repository.
- Rotate by updating the file, re-running the inject step, and restarting
  OpenCode.

### 6.9 Configure access

Choose Tailscale or Cloudflare Tunnel (section 10). Verify SSH and, if used,
the web dashboard.

### 6.10 Start the control plane

Run `omni-control` (section 9) and register the project. Configure
notifications.

### 6.11 Run the first vertical slice

One requirement -> SRS/ADR/RTM entry -> backend endpoint -> frontend page ->
UI token/wireframe -> tests -> PR to `develop` -> manual test. Merge only after
the owner approves the manual test.

---

## 7. Per-project model tiers

### 7.1 Important precedence finding

A project `opencode.json` `agent.model` override does **not** beat the agent
file's `model:` line. The agent file wins. Therefore per-project tiers must use
**project-local agent files**:

```
<project>/.opencode/agent/*.md
```

These override the global agents in `~/.config/opencode/agents/`.

### 7.2 Tier file

```json
{
  "t1": "kimi-code/k3.1-pro",
  "t2": "opencode/deepseek-v4.1-flash",
  "t3": "opencode/deepseek-v4.1-flash"
}
```

### 7.3 Agent groups (current Omni)

| Tier | Count | Agents |
|---|---|---|
| T1 | 14 | business-interpreter, use-case-modeler, requirements-writer, solution-architect, data-schema-modeler, api-contract-designer, ui-ux-designer, legacy-python-analyst, legacy-csharp-analyst, sast-scanner, dast-tester, dependency-auditor, pr-validator, privacy-compliance-reviewer |
| T2 | 23 | prioritization-agent, frontend-vue-engineer, frontend-react-engineer, backend-rust-engineer, backend-python-engineer, backend-csharp-engineer, unit-test-generator, schema-extractor, integration-tester, e2e-test-engineer, load-simulator, qa-validator, uat-mimic, accessibility-auditor, pipeline-engineer, infra-engineer, local-env-engineer, rollback-manager, release-manager, data-migration-engineer, logging-strategist, alerting-monitor, technical-writer |
| T3 | 4 | omni-orchestrator, codebase-explorer, traceability-keeper, github-operator |
| Image | 1 | web-image-generator (T2 chat model + Seedream 5.5 image call) |

### 7.4 Helper (planned)

`omni-set-tiers` should:

1. copy/refresh the 42 agents from the VM global install into
   `<project>/.opencode/agent/`;
2. rewrite `model:` for the T1/T2/T3 groups from `.omni/tiers.json`;
3. update `model`/`small_model` in `<project>/opencode.json`;
4. verify with `opencode debug agent`.

The helper must validate that every model ID exists in a configured provider
and stop on unknown models. No fallback models.

### 7.5 Current allocation

| Tier | Model | Cost |
|---|---|---|
| T1 | `kimi-code/k3.1-pro` | Kimi Code plan (1M on Pro) |
| T2 | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M |
| T3 | `opencode/deepseek-v4.1-flash` | $0.12 / $0.48 per 1M |
| Image | `seedream-5.5` (Zen image API) | $0.02 / 1K, $0.035 / 2K |

MiMo and other providers may remain configured for optional projects but are
not part of the current global allocation.

### 7.6 Provider authentication inside the VM

Authentication differs by provider; this matters for VM provisioning.

| Provider | Authentication | VM automation |
|---|---|---|
| **Kimi Code** | API key from the Kimi Code Console | Fully automated: `KIMI_API_KEY` in the one secrets file; provider uses `{env:KIMI_API_KEY}` |
| OpenCode Zen | API key | Fully automated |
| Xiaomi MiMo | API key | Fully automated (if used) |
| **Claude Code subscription** | OAuth/browser login through the Claude CLI | **Not fully automated**: one-time interactive login on the VM |
| Claude API | API key | Automated, but pay-as-you-go |

#### Kimi Code

- Kimi Code is an **API key**, not a browser session. "Logging in from OpenCode"
  means selecting **Kimi For Coding** and pasting the key created in the Kimi
  Code Console.
- Recommended for the VM: the `kimi-code` provider with
  `{env:KIMI_API_KEY}`. The provisioning script injects the key from the one
  secrets file; no prompt is needed.
- Alternative: `opencode auth login` once (interactive) -> Kimi For Coding ->
  paste the key. It is stored in the VM's `auth.json`; restart OpenCode.
- Verify: `opencode models | grep kimi-code/k3.1-pro` plus a live call.

#### Claude subscription

- Claude Code uses an **OAuth/browser login**, not an API key. A headless VM
  cannot complete the browser step alone.
- One-time login on the VM:
  1. install the official Claude Code CLI as `builder`;
  2. SSH with a callback port tunnel
     (`ssh -L <port>:127.0.0.1:<port> builder@<vm>`) or use the CLI's
     device-code/headless flow if available;
  3. run the login command; open the printed URL on the laptop; complete the
     flow; return to the VM;
  4. verify the CLI with a small prompt.
- Credentials live in the VM user profile (keychain/`~/.claude`). They are
  **not** in the one secrets file, the repository, cloud-init, or logs. VM
  snapshots contain them: protect snapshots and keep the VM single-user.
- Alternative: use an Anthropic API key (pay-as-you-go) for automation.
- `opencode-claude-auth` plugin: it can reuse Claude Code credentials, but it is
  third-party and using subscription credentials in third-party tools must be
  checked against Anthropic's terms. Do not silently switch Omni tiers to
  Claude.

#### Policy note

- The current model allocation policy excludes Anthropic and local runtimes.
  Using Claude as an Omni tier requires an explicit policy change/ADR.
  Running Claude Code as a manual side tool on the VM is a separate choice; it
  is not a T1/T2/T3 model.
- Kimi is allowed under the current Chinese-cloud allocation.

#### Provisioning implications

- API-key providers (Kimi, Zen, MiMo, GitHub, Proxmox) are injected from the one
  secrets file.
- Claude subscription OAuth is a one-time interactive
  `omni-login --provider claude` step after provisioning; the script prints the
  tunnel/device-code instructions and waits.
- Snapshot after the login; protect the snapshot.

---

## 8. Agent workflow and gates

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
- Release/deploy commands remain the owner's responsibility.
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

## 10. Remote access

### 10.1 Tailscale (recommended)

- Install Tailscale on the VM and the laptop.
- `tailscale up --ssh` on the VM.
- `ssh builder@<tailscale-name>`; run `opencode` inside `tmux`.
- No public ports; NAT is not a blocker.
- Optional `tailscale serve` for a web dashboard bound to localhost.

### 10.2 Cloudflare Tunnel + Access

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

- Do not expose Proxmox `:8006` or OpenCode without Access.

### 10.3 Rules

- Key-only SSH; no passwords; UFW; fail2ban.
- MFA/SSO on any browser-facing endpoint.
- Keep OpenCode bound to `127.0.0.1`; expose through Tailscale/Cloudflare only.
- Proxmox UI on LAN/VPN only.

---

## 11. One-command provisioning (planned)

Goal: one command creates the VM/container and bootstraps the project.

### 11.1 The one secrets file (never in the repo)

There is exactly **one** secrets file per operator or project. It is supplied to
the provisioning script by path and is **never committed to any repository**.

- **Location:** outside the project worktree, for example
  `~/.config/omni/<product>.secrets`, or a secret-manager export. If it must live
  under a project directory for convenience, git-ignore it and let the script
  verify it is not tracked; outside is safer.
- **Permissions:** `600`, owner only. The script refuses group/world-readable
  files.
- **Contents (environment-variable names only):**
  - model providers used by the project: `KIMI_API_KEY`,
    `OPENCODE_ZEN_API_KEY`, optional `XIAOMI_MIMO_API_KEY`, and any other
    policy-approved provider key;
  - `GITHUB_TOKEN` (scoped) or `GITHUB_DEPLOY_KEY_PATH` for the four repos;
  - `PROXMOX_VE_ENDPOINT` and `PROXMOX_VE_API_TOKEN` (least-privilege, not root);
  - `TAILSCALE_AUTH_KEY` or `CLOUDFLARE_TUNNEL_TOKEN`;
  - notification credentials such as `NTFY_URL`, `NTFY_TOPIC`, `NTFY_TOKEN`
    (or Gotify/Telegram/Discord equivalents).
- **Handling rules:** the script reads values locally and injects them into the
  VM/container at runtime over SSH. Values never appear in cloud-init, the spec,
  the repository, logs, shell history, or argv. Only the file path is an argument.
- **Refusal checks:** file missing, mode not `600`, inside a git worktree, or
  tracked by git → stop before creating anything.
- **Rotation:** update the file, re-run the inject step, restart OpenCode.

Defense-in-depth `.gitignore` entries, even though the file should live outside
the repo:

```gitignore
.env.local
*.secrets
omni.secrets
secrets/
```

**Inputs**

- `project.yaml` (non-secret): product, stack, repositories, tiers, VM specs
  (`provider: proxmox | host`), access choice.
- **One secrets file** outside the repo (section 11.1): model keys, GitHub
  scoped token/deploy key, Proxmox API token, Tailscale/Cloudflare token,
  notification credentials.
- Proxmox API token with VM clone/config/datastore permissions (not root), or
  the host hypervisor connection details, depending on `provider`.

**Command**

```bash
omni-provision --spec project.yaml \
  --secrets ~/.config/omni/<product>.secrets \
  --provider proxmox --dry-run
```

For a host hypervisor VM:

```bash
omni-provision --spec project.yaml \
  --secrets ~/.config/omni/<product>.secrets \
  --provider host --dry-run
```

**Steps**

1. Validate the spec, the single secrets file, its `600` mode, and that it is
   not tracked by git.
2. Create/clone the VM on `provider` (Proxmox default, or host hypervisor);
   set CPU/RAM/disk/hostname/SSH key. No secrets in cloud-init.
3. Boot and wait for SSH.
4. Install Docker/Podman, OpenCode, Omni, toolchains.
5. Inject the secrets into the VM runtime store over SSH; never write them to
   the project repository.
6. Clone the four repositories with the scoped identity.
7. Write the registry, per-project tiers, and worktrees.
8. Install/configure Tailscale or Cloudflare Tunnel.
9. Start/register the control plane.
10. Run verification (`opencode debug agent`, git status, health).
11. Take a snapshot/checkpoint.
12. Print the SSH/Tailscale name and next steps.

**Post-provision provider logins**

API-key providers are injected from the one secrets file. The Claude Code
subscription requires a one-time interactive login on the VM:

```bash
# API keys: inject/verify (no browser)
omni-login --project <product> --provider kimi

# Claude subscription: interactive OAuth; follow the printed tunnel/device-code flow
omni-login --project <product> --provider claude
```

Kimi's "login" is the Kimi Code API key; no browser is involved. Claude Code
credentials stay in the VM user profile, never in the one secrets file or the
repository.

**Rules**

- `--dry-run`/plan first; explicit approval for apply.
- Idempotent: verify/update an existing VM instead of duplicating.
- Secrets never in cloud-init, the spec, git, logs, or argv; post-boot injection
  only, from the one file.
- The script refuses a missing, world-readable, in-repo, or git-tracked secrets
  file.
- Scoped GitHub identity; no org admin.
- Snapshot after provisioning and before autonomous runs.
- Proxmox is the default provider; the host VM option uses the same bootstrap and
  guarantees.
- Claude OAuth tokens are never in the one secrets file, cloud-init, git, logs,
  or argv; they live in the VM user profile. Protect VM snapshots.
- Kimi "login" is an API key from the Kimi Code Console, not a browser OAuth
  session.

This is a planned feature; no provisioning script exists in Omni yet.

---

## 12. Security model

| Area | Rule |
|---|---|
| Isolation | One container per project inside a VM; no host home, no Docker socket, no `--privileged` |
| Secrets | One file outside the repo, mode 600, never committed; scoped, injected at runtime; rotate; never in repo/prompts/logs/cloud-init/argv |
| Provider auth | API keys from the one secrets file; Claude Code OAuth is a one-time interactive login in the VM user profile; OAuth tokens never in repo/cloud-init; protect VM snapshots |
| Network | Egress allowlist; block LAN, metadata, Proxmox API; no host network |
| Remote | Tailscale or Cloudflare Access with MFA; no public Proxmox/OpenCode |
| GitHub | Scoped deploy key/token; protected branches; PR-only; no force-push |
| Human gates | Manual-test approval, `develop` merge, `main` merge, deploy, repo create/delete |
| Resources | CPU/RAM/pids/disk limits; time/token/cost budgets; kill switch |
| Supply chain | Pinned images, lockfiles, dependency audit, no `curl | bash` in loops |
| Prompt injection | Treat repository/issue content as untrusted; limit egress/secrets |
| Recovery | VM snapshots, backups, reproducible images, restore drill |

---

## 13. Operations runbooks

### Daily

- Check `omni-status` and the dashboard; clear blocked tasks.
- Check PR/CI status and notifications.
- Check disk, CPU, RAM, container health.
- Review cost against the project budget.

### Start an autonomous batch

1. Ensure the project container is healthy and the workspace is clean.
2. Snapshot the VM.
3. Start the task queue/supervisor with a maximum runtime and budget.
4. Watch `omni-status` and notifications.
5. Stop on blocked/failed; do not retry indefinitely.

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

- [ ] A new project has four private repositories and a valid registry.
- [ ] All four repositories are cloned inside one project container; no
      per-repository environment.
- [ ] `opencode debug agent` shows the project's T1/T2/T3 models.
- [ ] A smoke task creates a worktree, branch, and PR to `develop`.
- [ ] The control plane records the task and the dashboard shows its status.
- [ ] A completion notification is received for done/blocked.
- [ ] The VM is reachable via Tailscale or Cloudflare Access; no public ports.
- [ ] No host secrets or host home are mounted in the container.
- [ ] The single secrets file is outside the repo, mode 600, untracked; the
      provisioning script rejects a tracked or world-readable file.
- [ ] No secret appears in cloud-init, the spec, logs, argv, or the repository.
- [ ] Kimi is authenticated with `KIMI_API_KEY` and verified without a browser
      login.
- [ ] If Claude is used, the one-time Claude CLI OAuth login works on the VM;
      no OAuth token is in the repo or the one secrets file.
- [ ] A VM snapshot/restore is tested.
- [ ] No release/tag/main merge happens without explicit human approval.

---

## 15. Current vs planned

| Capability | Status |
|---|---|
| 42 agents, 21 skills | Current |
| Four-repo registry and orchestrator flow | Current |
| Per-project tiers via project-local agents | Current (manual); helper planned |
| Kimi T1 / DeepSeek T2/T3 / Seedream image agent | Current |
| Kimi API-key provider in the VM | Current; fully automatable |
| Claude Code subscription on the VM | Design; one-time interactive OAuth login |
| `omni-login` post-provision provider step | Planned |
| VM placement: Proxmox default / host VM option | Design; provisioning manual |
| Docker/VM sandbox | Design; provisioning manual |
| Single never-committed secrets file | Design; enforced by provisioning script (planned) |
| Tailscale/Cloudflare access | Design; setup manual |
| Control plane task ledger/dashboard/notifications | Planned |
| One-command provisioning | Planned |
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
  --mount type=bind,src=/srv/omni/acme,dst=/workspace,rw \
  --network omni-egress \
  -e OPENCODE_ZEN_API_KEY -e KIMI_API_KEY -e GITHUB_TOKEN \
  omni-builder:latest
```

## Appendix D — Remote access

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

## Appendix I — Secrets file template

Path: `~/.config/omni/<product>.secrets` (outside the repo), mode `600`.
Names only; values come from the secret manager.

```dotenv
# Model providers (policy-approved only)
KIMI_API_KEY=<from secret manager>
OPENCODE_ZEN_API_KEY=<from secret manager>
XIAOMI_MIMO_API_KEY=<from secret manager>   # optional

# GitHub (scoped to the four repos; never org admin)
GITHUB_TOKEN=<from secret manager>
# or: GITHUB_DEPLOY_KEY_PATH=<path to deploy key>

# Proxmox (least privilege; clone/config/datastore only)
PROXMOX_VE_ENDPOINT=<from secret manager>
PROXMOX_VE_API_TOKEN=<from secret manager>

# Remote access (one of)
TAILSCALE_AUTH_KEY=<from secret manager>
# or: CLOUDFLARE_TUNNEL_TOKEN=<from secret manager>

# Notifications (optional)
NTFY_URL=<from secret manager>
NTFY_TOPIC=<from secret manager>
NTFY_TOKEN=<from secret manager>
```

The provisioning script reads this file locally, verifies `600`, verifies it is
not inside a git worktree or tracked by git, and injects the values into the VM
runtime store over SSH. The file itself is never copied into the project
repository or cloud-init.

> **Claude OAuth note:** the template above is for API keys/tokens only. Claude
> Code subscription credentials are produced by the interactive Claude CLI login
> in the VM user profile (keychain/`~/.claude`); they are never stored in this
> file, the repository, or cloud-init.
