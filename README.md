# Omni-Agent-Builder

**An OpenCode-based software factory: 43 specialized AI agents, 22 reusable skills, and enforceable SDLC policies that orchestrate the full product lifecycle — business context, requirements, architecture, data/API design, UI/UX, implementation (Rust/Python/C#/Vue/React), testing, security, observability, releases, and legacy reverse-engineering — across user-registered GitHub repositories, with human-approval gates and decision-log discipline built in.**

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
- 43 OpenCode agent prompt files under `.opencode/agent/`
- 22 reusable OpenCode skills under `.opencode/skills/`
- Global setup scripts under `scripts/` (installer + interactive project setup for bash and fish)
- Project-agnostic Proxmox base-VM provisioning (`scripts/omni-vm.py`, JSON config, native Proxmox API + base bootstrap)
- `docs/vocabulary.md` (shared jargon glossary) and `docs/agent-skill-audit-2026-09-28.md` (revision tracking)

## Base VM provisioning (Proxmox)

The base VM is **project-agnostic**: project names, repositories, ports, and
credentials do not appear in the VM config or provisioning logic. Projects are
configured separately and will run as containers/workspaces on the base VM.
See [`docs/proxmox-vm-provisioning.md`](docs/proxmox-vm-provisioning.md).

### Files and locations

| Path | Purpose | Committed? |
|---|---|---|
| `config/omni-vm.example.json` | Generic, sanitized VM example using documentation IPs/placeholders | Yes |
| `config/omni-vm.schema.json` | JSON Schema describing the VM config shape | Yes |
| `config/omni-providers.example.json` | Generic example cloud-provider config (OpenCode Zen/Go, MiMo, limits, defaults) | Yes |
| `config/projects/example-project.example.json` | Generic example project config | Yes |
| `scripts/omni-config.py` | Interactive generator/validator for operator configs | Yes |
| `scripts/omni-deploy.py` | End-to-end deploy: VM + secrets/SSH sync + project workspace/container | Yes |
| `scripts/omni-project.py` | Project workspace/container runner on the VM | Yes |
| `scripts/omni-sync-env.py` | Operator-side secret env push into the project `.omni-local/env` | Yes |
| `scripts/omni-open.sh` | Explicit project launcher that loads `.omni-local/env` and runs `opencode --standalone` | Yes |
| `scripts/opencode-wrapper.sh` | Installed as `/usr/local/bin/opencode` on the VM; loads nearest `.omni-local/env` and uses an env-aware standalone server | Yes |
| `config/opencode-sandbox-permissions.json` | Permissive VM/project OpenCode permission profile | Yes |
| `~/.config/omni/omni-vm.json` | Your machine-specific VM config (homelab values, IPs, paths, token file reference) | No |
| `~/.config/omni/providers.json` | Your cloud provider config (OpenCode Zen/Go + MiMo models, limits, defaults) | No |
| `~/.config/omni/secrets/<slug>.env` | Operator-side secret env file (API keys; never in git) | No |
| `~/.config/omni/projects/<slug>.json` | Your per-project configs (separate from the VM) | No |

The repository examples use placeholders such as `pve-node-01.example.net`,
`192.0.2.10`, and `your-org/example-product-*` so anyone can reproduce the
setup. Your real homelab and project values belong in the operator files under
`~/.config/omni/`.

### Quick start

```bash
# Interactive generator (prompts with defaults; writes ~/.config/omni/omni-vm.json mode 600)
python3 scripts/omni-config.py init-vm

# Optional: create a generic per-project config at ~/.config/omni/projects/<slug>.json
python3 scripts/omni-config.py init-project example-product

# Validate the VM config and all project configs (no Proxmox calls)
python3 scripts/omni-config.py validate

# Read-only Proxmox preflight, then owner-triggered apply
python3 scripts/omni-vm.py plan  --config ~/.config/omni/omni-vm.json
python3 scripts/omni-vm.py apply --config ~/.config/omni/omni-vm.json

# End-to-end deployment: VM apply + secrets/SSH sync + project workspace/container
python3 scripts/omni-deploy.py \
  --vm-config ~/.config/omni/omni-vm.json \
  --project-config ~/.config/omni/projects/locateflow.json --yes
```

`init-vm` refuses to overwrite an existing file unless `--force` is passed.
`apply` changes nothing until the owner runs it and confirms (or passes
`--yes`). Post-boot bootstrap installs Docker, OpenCode, an Omni checkout, and
optionally the Tailscale package. `omni-deploy.py` is the recommended
one-command flow: it runs VM apply, syncs project secrets/SSH keys, uploads the
project config, and provisions the project workspace/container. `omni-vm.py
apply` alone does not install project secrets.

Manual alternative: `cp config/omni-vm.example.json ~/.config/omni/omni-vm.json`,
then `chmod 600` and edit it.

### Operator config (`~/.config/omni/`)

`~/.config/omni/` is the **operator machine** configuration directory. It is
outside the Omni repository and outside project repositories.

```text
~/.config/omni/                 # mode 700; operator-owned, never committed
├── omni-vm.json               # mode 600; project-agnostic Proxmox VM config
├── providers.json             # mode 600; OpenCode Zen / OpenCode Go / MiMo providers + limits + defaults
├── secrets/                   # mode 700
│   └── <slug>.env             # mode 600; API keys/PATs (source for omni-sync-env)
└── projects/                  # mode 700
    └── <slug>.json            # mode 600; one file per product/project
```

- `omni-vm.json` describes the base VM only: Proxmox node/endpoint/token
  reference, VM identity/resources/network, SSH bootstrap settings, and
  OpenCode/Omni/Tailscale installation. It must never contain project names,
  repositories, ports, or raw secrets. Its `bootstrap.providers_file` points to
  `~/.config/omni/providers.json`.
- `providers.json` is the single configuration file for the cloud model
  services: OpenCode Zen (`OPENCODE_ZEN_API_KEY`; `opencode/deepseek-v4.1-flash`
  for T1-Doer/T2/T3), OpenCode Go (`OPENCODE_API_KEY`; `opencode-go/minimax-m4`
  for T1-Design and `opencode-go/glm-5.4` for T1-Critic), and optional/manual
  MiMo (`XIAOMI_MIMO_API_KEY`), their base URLs, models, and explicit
  context/input/output limits. `omni-vm-bootstrap.sh` uploads it and generates
  the VM's global `~/.config/opencode/opencode.json` from it (no provider
  definitions are hardcoded in the branch).
- `secrets/<slug>.env` holds the operator-side secret values (API keys, GitHub
  PAT, etc.). `omni-sync-env.py push` streams them to the VM's
  `secrets.env_file` and project `.omni-local/env` (mode 600) and uploads the
  SSH key pairs configured in `secrets.ssh_keys` to `.omni-local/ssh/`.
- `projects/<slug>.json` describes one product: stack, repositories, tiers,
  ports, local runtime scripts, and the `secrets` contract. It contains no
  secret values.
- Project `.omni-local/` on the VM remains the runtime secret location for the
  project container; it is populated from the operator config files above.
- Generator behavior:
  - `omni-config.py init-vm` prompts interactively for VM fields with generic
    defaults; it validates the generated config and refuses overwrite without
    `--force`.
  - `omni-config.py init-project <slug>` creates a generic four-repo project
    template; edit repository URLs/stack/ports afterward.
  - `omni-config.py validate` validates `omni-vm.json` and all
    `projects/*.json` files offline (no network/Proxmox calls).
- Back up these operator files if needed; do not commit them. `install.sh` /
  `install.fish` install `omni-config` into `~/.local/bin`.

### `omni-vm.json` property reference

#### Top level

| Property | Required | Description |
|---|---|---|
| `$schema` | No | Optional path to `omni-vm.schema.json` for editor validation. |
| `provider` | Yes | Must be `"proxmox"`. |
| `proxmox` | Yes | Proxmox connection and node settings. |
| `vm` | Yes | VM image, resources, network, cloud-init, and identity. |
| `ssh` | No | SSH settings used for post-boot bootstrap. Defaults to the cloud-init user/key. |
| `bootstrap` | No | Post-boot OpenCode/Omni installation. Defaults to enabled. |

#### `proxmox`

| Property | Required | Description |
|---|---|---|
| `endpoint` | One of `endpoint` / `endpoint_env` | Proxmox API base URL, e.g. `https://192.0.2.1:8006/`. The tool appends `/api2/json` internally. |
| `endpoint_env` | No | Environment variable name that overrides `endpoint` when set (default `PROXMOX_VE_ENDPOINT`). |
| `api_token_env` | No | Environment variable holding the full token (`user@realm!tokenid=secret`). Default `PROXMOX_VE_API_TOKEN`. |
| `token_id` | With `token_secret_file` | Token identifier, e.g. `user@pve!tokenid`. Used to assemble a token from a secret file. |
| `token_secret_file` | With `token_id` | Path to a `0600` operator-owned file containing only the token secret. The secret is read in-process and never printed. |
| `insecure` | No | Skip TLS verification for the self-signed Proxmox certificate. Default `true`. |
| `timeout` | No | HTTP timeout in seconds. Default `60`. |
| `node` | Yes | Exact Proxmox node name that hosts the VM, e.g. `pve-node-01`. |

Token precedence: `api_token_env` value first; otherwise
`token_id` + `token_secret_file`. Never put raw tokens in the JSON or commit
them.

#### `vm`

| Property | Required | Description |
|---|---|---|
| `name` | Yes | Proxmox VM name. Keep it project-agnostic, e.g. `omni-01`. |
| `vm_id` | Yes | Cluster-wide unique Proxmox VMID (must not exist). |
| `image.url` | Yes | HTTP(S) URL of a cloud image (Debian 13 `genericcloud` qcow2 by default). |
| `image.filename` | Yes | Plain filename stored in the import storage, e.g. `debian-13-genericcloud-amd64.qcow2`. |
| `image.checksum` | No | Optional expected checksum string. |
| `image.checksum_algorithm` | No | Checksum algorithm when `image.checksum` is set (default `sha512`). |
| `storage` | Yes | Proxmox storage for the VM OS disk and cloud-init drive; must allow `images` content. |
| `import_storage` | Yes | Proxmox storage for the downloaded cloud image; must allow `import` content. |
| `cores` | Yes | Number of vCPU cores. |
| `cpu_type` | No | Proxmox CPU model, default `x86-64-v2-AES`. |
| `memory_mb` | Yes | Dedicated memory in MiB. |
| `disk_gb` | Yes | OS disk size in GiB; resized after import (shrinking is not supported). |
| `ostype` | No | Proxmox OS type, default `l26` (Linux 2.6+). |
| `bridge` | Yes | Proxmox bridge for the single management NIC, e.g. `vmbr0`. |
| `network.ipv4` | Yes | Bare IPv4 address for cloud-init; no CIDR suffix. |
| `network.prefix` | Yes | IPv4 prefix length (8–30). |
| `network.gateway` | Yes | Default IPv4 gateway. |
| `network.dns` | Yes | Non-empty list of DNS server IPs. |
| `cloud_init.user` | Yes | Cloud-init/SSH user name; Debian genericcloud default is `debian`. |
| `cloud_init.ssh_public_key_path` | Yes | Path to an existing **public** key (`.pub`) to inject; never a private key. |
| `agent` | No | Enable the QEMU guest agent, default `true`. |
| `onboot` | No | Start the VM when the Proxmox node boots, default `true`. |
| `tags` | No | List of Proxmox tags for the VM; keep them generic (`omni`, `base`). |

#### `ssh`

Used only after the VM is created to upload the Omni checkout and run the
bootstrap script.

| Property | Required | Description |
|---|---|---|
| `user` | No | SSH/bootstrap user; defaults to `vm.cloud_init.user`. |
| `port` | No | SSH port, default `22`. |
| `use_agent` | No | Use the local ssh-agent key (default `true`). If `false`, `private_key_path` is required. |
| `public_key_path` | No | Public key used to select the agent key (`.pub`); defaults to `vm.cloud_init.ssh_public_key_path`. |
| `private_key_path` | When `use_agent` is false | Path to the SSH private key. Never commit it or put it in JSON. |
| `known_hosts_path` | No | Known-hosts file for the new VM; default `~/.ssh/known_hosts.omni`. `accept-new` is used on first connect. |

#### `bootstrap`

| Property | Required | Description |
|---|---|---|
| `enabled` | No | Run post-boot installation, default `true`. `--no-bootstrap` overrides this to skip. |
| `user` | No | Target user; defaults to `vm.cloud_init.user`. |
| `docker` | No | Install `docker.io` and enable the Docker service, default `true`. |
| `workspace_root` | When enabled | Generic workspace directory created on the VM, e.g. `/home/debian/workspace`. |
| `extra_packages` | No | Extra apt package names to install. |
| `opencode.install_url` | No | Official OpenCode installer URL, default `https://opencode.ai/install`. |
| `opencode.version` | No | Optional OpenCode version passed to the installer. |
| `tailscale.enabled` | No | Install the Tailscale package during bootstrap; default `false`. With an auth key configured, bootstrap also joins the tailnet automatically. |
| `tailscale.install_url` | No | Tailscale install script URL, default `https://tailscale.com/install.sh`. |
| `tailscale.auth_key_env` | No | Name of the environment variable holding a Tailscale auth key (e.g. `TAILSCALE_AUTH_KEY`). Never put the key value in the config. Requires `enabled: true`. |
| `tailscale.auth_key_file` | No | Path to an operator-owned file containing the Tailscale auth key (mode 600); alternative to `auth_key_env`. Requires `enabled: true`. |
| `tailscale.ssh` | No | Pass `--ssh` to `tailscale up` (Tailscale SSH per tailnet ACL), default `true`. |
| `omni.source` | No | `local` (default; uploads the local checkout) or `git` (clones `omni.repo_url`). |
| `omni.path` | No | Local Omni checkout path for `source: local`. Empty means the current repo root. **Consequence:** `apply` uploads whatever files are at this path to the VM; if it points to a worktree and that worktree changes branch/is removed, the uploaded Omni content changes or the upload fails. Point it to a stable copy before applying. |
| `omni.repo_url` | When `source: git` | Git URL to clone on the VM. |
| `omni.ref` | No | Git branch/tag for `source: git`, default `develop`. |
| `omni.target_dir` | Yes | Directory for the Omni checkout on the VM, e.g. `/home/debian/omni-agent-builder`. |

### Project config reference (separate from the VM)

Project files live outside the VM config under
`~/.config/omni/projects/<slug>.json`; the generic example is
`config/projects/example-project.example.json`. They contain no secrets.

| Property | Required | Description |
|---|---|---|
| `project` | Yes | Project slug (e.g. `example-product`). |
| `name` | No | Human-readable name. |
| `description` | No | Short description. |
| `workspace` | No | Project directory on the VM; default `~/workspace/<project>`. |
| `stack` | Yes | `backend` (`rust`/`python`/`csharp`), `frontend` (`vue`/`react`), `database` (e.g. `postgres`). |
| `repos` | Yes | Map of repository role to `{ssh_url, local_path, purpose, branch?}`. Roles are arbitrary; the example uses the four core roles and extra roles (`deploy`, `www`) are allowed. `local_path` is relative to the project workspace. Optional `branch` selects the branch at clone time. |
| `tiers` | No | Per-project model tier IDs (`t1` Doer, `t1_design`, `t1_critic`, `t2`, `t3`). Defaults match the Omni model policy. |
| `container` | No | Optional project container settings: `enabled` (default `true`), `name` (default `omni-<project>`), `image` (default `debian:trixie-slim`), `memory` (default `4g`), `cpus` (default `2`). |
| `secrets` | No | Secret-file contract: `env_file` (remote path, e.g. `~/.config/omni/secrets/<slug>.env`), `source_file` (local operator secret file), `required_env`, `optional_env`, and `ssh_keys` (operator-side private-key paths; `.pub` siblings are uploaded too). No secret values are stored in the project JSON. |
| `ports` | No | Reserved port range and prototype/API ports. |
| `local_env` | No | Local runtime definition: `runtime`, `cwd`, `services` (name/kind/engine/container/host/port), and `scripts` (`up`, `down`, `migrate`). |

The VM config never reads this file.

### Project provisioning (`omni-project.py`)

Run on the VM as the project user (`debian`) after placing the project config
on the VM (`~/.config/omni/projects/<slug>.json`):

```bash
# Operator machine: push project secret values from local env/source file to VM
python3 scripts/omni-sync-env.py push \
  --project-config ~/.config/omni/projects/<slug>.json \
  --vm-config ~/.config/omni/omni-vm.json

# On the VM:
python3 scripts/omni-project.py validate --config ~/.config/omni/projects/<slug>.json
python3 scripts/omni-project.py plan     --config ~/.config/omni/projects/<slug>.json
python3 scripts/omni-project.py apply    --config ~/.config/omni/projects/<slug>.json --yes
# On the VM, start OpenCode with the project environment loaded:
omni-open
```

`omni-sync-env.py push` reads the required/optional key names from the
project config's `secrets` block, takes values from the operator process
environment or the local `secrets.source_file` (default `auto` chooses the
file if present), writes the remote `secrets.env_file` and project
`.omni-local/env`, both mode 600, over SSH stdin, and uploads `secrets.ssh_keys`
pairs into `.omni-local/ssh/`; it never prints values. `omni-project.py apply`
also syncs `secrets.env_file` into `.omni-local/env` and recreates the project
container when the env content changes (so OpenCode inside the container
receives the keys).

`apply`:

- creates the workspace, `.omni/`, `.omni-local/` (700), `.omni-local/ssh/`
  (700), and `.worktrees/`;
- clones/verifies every configured repo; existing SSH keys under
  `.omni-local/ssh/` or the SSH agent are used for Git; HTTPS repos can use
  `GITHUB_TOKEN` from `.omni-local/env` through a temporary askpass helper;
- writes `.omni/project.json`, `.omni/orchestrator.config.json`,
  `.omni/tiers.json`, `.omni/repo-registry.schema.json`, and a project-local
  `opencode.json` with the permissive sandbox permission profile;
- starts/reuses a persistent Docker container named `omni-<project>` with the
  workspace mounted at `/workspace`, no Docker socket, `cap-drop ALL`,
  `no-new-privileges`, memory/CPU limits, and host OpenCode binary/config
  mounted when available.

No secret values are generated or printed. If a private repo cannot be cloned,
the script stops with the missing-access hint; place an existing SSH key in
`.omni-local/ssh/` (or configure the SSH agent) and rerun.

#### VM/project sandbox permissions

`omni-vm-bootstrap.sh` writes a global `~/.config/opencode/opencode.json` with
the permissive V2 profile from `config/opencode-sandbox-permissions.json`;
`omni-project.py` writes the same profile into each project `opencode.json`.
OpenCode 2.x uses the ordered `permissions` array (`action`, `resource`,
`effect`); the old V1 `permission` object is removed.

- Broad rules allow all actions/resources (`*`) and shell commands, so normal
  shell/build/test commands run without prompting;
- `ask` is retained for merges/pushes/deploys touching `main`, `prod`, or
  `release` branches, `gh pr merge`, `gh release`, `gh workflow run *deploy*`,
  `kubectl` mutations, `helm` release actions, `argocd`, `tofu/terraform apply`
  or destroy, `ansible-playbook`, `make deploy/release/apps/prod/down/destroy`,
  and production image/compose actions;
- the deny list remains: `rm -rf*`, force-push/delete, repo create/delete/edit,
  `git remote add/remove`, `git init`, `sudo`, `chown`, `dd`, `mkfs*`,
  shutdown/reboot;
- `external_directory` is allowed inside the dedicated sandbox;
- **tmux terminal support:** bootstrap installs `kitty-terminfo` and
  `ncurses-term` so `tmux` works when connected from a Kitty terminal
  (`xterm-kitty`);
- **agent permission blocks are stripped** from the VM's agent files during
  bootstrap/project setup. OpenCode appends agent rules last, so leaving the
  repo's V1 per-agent `"*": "ask"` block in place would override the sandbox
  profile and cause shell prompts;
- context/cache defaults baked into the generated configs:
  - model limits: `1,048,576` context/input for `opencode/deepseek-v4.1-flash`
    (`393,216` output), `opencode-go/minimax-m4` (`262,144` output), and
    `opencode-go/glm-5.4` (`131,072` output);
  - `compaction`: `auto: true`, `background: true`, `keep.tokens: 15000`,
    `buffer: "1%"` (compacts near the model limit);
  - `warming`: enabled with `interval: "auto"` and `duration: "30 minutes"`
    to keep recently active sessions' prompt cache warm. Warming sends
    periodic transient model requests and can incur provider costs.

#### Why the VM showed ~200K context instead of 1M

OpenCode Zen exposes `opencode/deepseek-v4.1-flash-free` without credentials;
the paid `opencode/deepseek-v4.1-flash` (1,048,576 context) is only available
when `OPENCODE_API_KEY` (OpenCode 2.x) / `OPENCODE_ZEN_API_KEY` is loaded.
Plain `opencode` on the VM host does not load `.omni-local/env`, and a
previously started shared background service may also have been started
without those keys, so OpenCode falls back to/selects the free model and shows
a smaller context window. The VM wrapper links `opencode` to an env-loading
launcher and `omni-sync-env.py` writes both Zen variable names.

The VM bootstrap installs the OpenCode wrapper at `~/.opencode/bin/opencode`
(PATH-first) and `/usr/local/bin/opencode`; it finds the nearest project
`.omni-local/env`, loads it into the OpenCode process, and uses
an environment-aware standalone server. Either command now works on the VM
host:

```bash
cd /home/debian/workspace/locateflow
opencode            # wrapper loads .omni-local/env
# or
omni-open
```

Existing sessions retain their previously selected model: close/reopen the TUI
or use `/models` and choose `opencode/deepseek-v4.1-flash` (not the `-free`
variant). A previously started shared background service may still be keyless;
the wrapper uses a private standalone server so it is unaffected.

Permissions are guardrails, not a security boundary. Keep GitHub branch
protection for `main`, production deploy credentials outside the VM, and human
approval for production.

### What `omni-vm.py` does

- `validate`: checks JSON shape, required fields, public key format, SSH paths,
  and token source availability without network calls.
- `plan`: read-only Proxmox checks — API version, node, VMID availability,
  storage content types, and cloud image presence. It prints the planned VM and
  writes nothing.
- `apply`: owner-triggered create flow — downloads/imports the cloud image if
  absent, creates the VM with cloud-init, resizes the disk, starts it, waits for
  SSH, uploads the Omni checkout, and runs `scripts/omni-vm-bootstrap.sh`
  (Docker + OpenCode + Omni + optional Tailscale package; no project names,
  repositories, or secrets).
- `bootstrap`: re-run only the post-boot install on an existing VM (useful if
  first-boot cloud-init or package installation was interrupted).
- `--no-bootstrap`: skip the post-boot install.
- `--yes`: skip the interactive confirmation prompt in `apply`.

### Tailscale remote access

Set `bootstrap.tailscale.enabled` to `true` to install the Tailscale package on
the VM during bootstrap. There are two ways to join the tailnet:

**Automatic (auth key).** Set `bootstrap.tailscale.auth_key_env` to the name of
an environment variable that holds a Tailscale auth key, or point
`bootstrap.tailscale.auth_key_file` at an operator-owned file (mode 600). The
key value never appears in `omni-vm.json` or on the remote command line:
`omni-vm.py` uploads it over SSH to a `600` temp file, the bootstrap script runs
`tailscale up --auth-key=file:<tmp>` (adding `--ssh` when `tailscale.ssh` is
true, the default), prints the assigned Tailscale IPv4, and deletes the temp
file.

```json
"bootstrap": {
  "tailscale": {
    "enabled": true,
    "auth_key_env": "TAILSCALE_AUTH_KEY",
    "ssh": true
  }
}
```

```bash
# bash / zsh
export TAILSCALE_AUTH_KEY="$(cat ~/.config/omni/secrets/tailscale-auth.key)"  # keep the value out of git
omni-vm apply --config ~/.config/omni/omni-vm.json
# or, to join an existing VM without re-creating it:
omni-vm bootstrap --config ~/.config/omni/omni-vm.json
```

```fish
# fish
set -gx TAILSCALE_AUTH_KEY (cat ~/.config/omni/secrets/tailscale-auth.key | string trim)
omni-vm apply --config ~/.config/omni/omni-vm.json
# or, to join an existing VM without re-creating it:
omni-vm bootstrap --config ~/.config/omni/omni-vm.json
```

Fish users can instead keep the variable in a mode-600 startup file such as
`~/.config/fish/conf.d/tailscale-env.fish` (`set -gx TAILSCALE_AUTH_KEY tskey-…`);
fish sources it automatically at every startup, so no `export` is needed.

The auth key is consumed by the join: a **single-use** key only works for one
VM creation, so create a **reusable** key (or a fresh single-use key for every
`apply`). If the key was already used, bootstrap stops at `tailscale up` with
`backend error: invalid key` and the VM is left without OpenCode/Omni until a
valid key is supplied and `omni-vm.py bootstrap` (or `omni-deploy.py`) is re-run.

**Owner login (no key).** If neither `auth_key_env` nor `auth_key_file` is set,
bootstrap only installs the package:

1. Install Tailscale on your workstation and sign in to your tailnet.
2. SSH to the VM over the LAN (`ssh debian@<vm-ip>`), then run
   `sudo tailscale up --ssh` and complete the browser login prompt.
3. From the workstation (same tailnet), verify `tailscale status` and connect
   using the VM's MagicDNS name, e.g. `ssh debian@omni-01`.

From a phone on mobile data in either mode: install the Tailscale app and sign
in to the same tailnet, then SSH to the VM's MagicDNS name (Tailscale SSH via
`--ssh`) or use `sudo tailscale serve` to expose a local web UI **only inside
your tailnet**. Do not expose Proxmox `:8006` or public ports.

Tailscale is a private WireGuard-based tailnet; no router port forwarding or
public IP is required.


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
| Copy registry schema | `~/.config/opencode/instructions/repo-registry.schema.json` (only if missing) |
| Create PATH links | `~/.local/bin/setup-omni` → bash script |
| | `~/.local/bin/setup-omni.fish` → fish script |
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
│   └── omni-refresh-permissions.py    # Generates project-scoped permissions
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
    │   └── 43 agent prompt files
    └── skills/
        └── 22 reusable skill folders
```

## Important Files

### `opencode.json`

Root OpenCode configuration. Sets the default agent to `omni-orchestrator`, configures providers (OpenCode Zen, OpenCode Go, Xiaomi MiMo), loads skills from `.opencode/skills`, and defines security permissions (deny force-push, repo creation, `rm -rf`; allow read/glob/grep; ask for edit/bash/webfetch).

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

Thinkers + builders + operators model routing over Chinese cloud models only (no Anthropic, no local runtimes). `opencode/deepseek-v4.1-flash` for T1-Doer/T2/T3, `opencode-go/minimax-m4` for T1-Design (UI/UX), `opencode-go/glm-5.4` for T1-Critic (read-only advisory second review).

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
- `review-critic` (read-only advisory second reviewer)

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

Reusable skills currently defined (22):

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

- `model-allocation`: T1-Doer/T1-Design/T1-Critic thinkers plus T2/T3 routing over Chinese cloud models (`opencode/deepseek-v4.1-flash`, `opencode-go/minimax-m4`, `opencode-go/glm-5.4`).
- `requirements-quality`: Gherkin acceptance criteria, NFR taxonomy, testability lint.
- `api-design`: REST conventions, error envelope, pagination, idempotency, versioning.
- `data-modeling`: naming rules, expand/contract migrations, data lifecycle.
- `test-strategy`: test pyramid, traceability tags, synthetic-only test data.
- `typescript-quality`: strict TS baseline, boundary parsing, sound state modeling, typed React/Vue components, type-level tests, `ts-reset` caveat (frontend TS only; Node/TS backend excluded).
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
- Providers: OpenCode Zen (`opencode/...`), OpenCode Go (`opencode-go/...`), Xiaomi MiMo (`mimo/...`, optional/manual)
- Security permissions: three-tier model per `.omni/autonomy-policy.md` — the development-autonomy map allows reads/checks/tests/builds/project scripts/feature pushes/CI status; consequential actions (rm/mv/curl/docker compose/raw DB clients/merges/config) stop for approval; dangerous actions (force-push, `rm -rf`, repo create/delete, sudo) are blocked. Project-scoped paths and per-repo CI patterns are generated from the registry.
- External directory access: generated per project (`scripts/omni-refresh-permissions.py`) — project dir, registered repos, clone base, worktree root, and `/tmp/opencode` are allowed.

To customize, edit `opencode.json` directly or refer to `manual-opencode-setup.md` for the full configuration reference.

Required environment variables:

```text
GITHUB_TOKEN
OPENCODE_ZEN_API_KEY
OPENCODE_API_KEY
```

- `GITHUB_TOKEN` is used for GitHub API operations only; SSH keys handle Git clone/fetch/push.
- `OPENCODE_ZEN_API_KEY` authenticates the `opencode` provider (OpenCode Zen: `opencode/deepseek-v4.1-flash`, Seedream 5.5 image model).
- `OPENCODE_API_KEY` authenticates the `opencode-go` provider (OpenCode Go: `opencode-go/minimax-m4`, `opencode-go/glm-5.4`). `omni-sync-env.py` writes it as an alias of `OPENCODE_ZEN_API_KEY` when only the Zen variable is set.
- `XIAOMI_MIMO_API_KEY` (optional/manual) authenticates the `mimo` provider (Xiaomi MiMo API; not part of the active allocation).
- Do not commit real secret values.

### Model Allocation (T1 Doer/Design/Critic + T2/T3)

All Omni agents run on Chinese cloud models. Anthropic models and local runtimes (vLLM, Ollama, llama.cpp) are excluded by decision. Zen `-free` tiers are excluded because of daily usage limits and data-usage terms. Kimi models were removed (2026-12-28, cost); there is no escalation model.

| Tier | Model | Context | Used for |
|---|---|---|---|
| T1-Doer | `opencode/deepseek-v4.1-flash` | 1M / 384K | Strategy, requirements, architecture, schema/API design, legacy analysis, primary security analysis, PR gate decision (single gatekeeper) |
| T1-Design | `opencode-go/minimax-m4` | 1M / 262K | UI/UX design specialist (multimodal text/image/video) |
| T1-Critic | `opencode-go/glm-5.4` | 1M / 131K | Read-only advisory second reviewer for security analysis and PR validation |
| T2 Builders | `opencode/deepseek-v4.1-flash` | 1M / 384K | Backend/frontend code generation, unit tests, QA, DevOps, observability, documentation, schema extraction |
| T3 Operators | `opencode/deepseek-v4.1-flash` | 1M / 384K | Orchestration routing, codebase search, traceability, GitHub API operations |

| Work type | Model | Tier |
|---|---|---|
| Orchestration | `opencode/deepseek-v4.1-flash` | T3 |
| Strategy and definition | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Design and architecture | `opencode/deepseek-v4.1-flash` | T1-Doer |
| UI/UX design | `opencode-go/minimax-m4` | T1-Design |
| Legacy analysis | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Security analysis — primary | `opencode/deepseek-v4.1-flash` | T1-Doer |
| Security analysis — second reviewer | `opencode-go/glm-5.4` | T1-Critic |
| PR validation — gate | `opencode/deepseek-v4.1-flash` | T1-Doer |
| PR validation — second reviewer | `opencode-go/glm-5.4` | T1-Critic |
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

- Every model ID must include its provider prefix (`opencode/...` or `opencode-go/...`).
- Provider split: DeepSeek V4.1 Flash 1214 is Zen-only (`opencode/deepseek-v4.1-flash`); `opencode-go/*` is used only for T1-Design (`opencode-go/minimax-m4`) and T1-Critic (`opencode-go/glm-5.4`).
- If a configured model is unavailable, stop and ask; never substitute silently.
- The T1-Critic (`opencode-go/glm-5.4`) is read-only and advisory: its findings are adjudicated by the T1-Doer gatekeeper (`sast-scanner` / `pr-validator`).
- Keep model IDs in sync across agent frontmatter, `.omni/model-allocation-policy.md`, `opencode.json`, `manual-opencode-setup.md`, and `.github/workflows/validate.yml`.
- A 1M-token context is a limit, not permission to load entire repositories blindly.
- Kimi K3.1 Pro removed; MiMo optional/manual only; `opencode/glm-5.3*` superseded by `opencode-go/glm-5.4`.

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
