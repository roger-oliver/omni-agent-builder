# Project-agnostic Omni base VM on Proxmox

**Status:** first slice implemented; not applied to Proxmox.  
**Scope:** creates one project-agnostic Omni base VM from Debian 13
`genericcloud` using the native Proxmox API, then installs OpenCode and Omni
over SSH. Projects are configured separately in project JSON files and are
never referenced by the VM config, VM name, or Proxmox provisioning.

## What this does

- Reads one JSON VM config (example:
  [`../config/omni-vm.example.json`](../config/omni-vm.example.json)).
- Validates config and local prerequisites without network calls.
- `plan` performs read-only Proxmox preflight: endpoint/token, node, VMID
  availability, storage content, and cloud image presence.
- `apply` (owner-triggered):
  1. downloads the Debian 13 cloud image to the import storage if absent;
  2. creates one VM (cloud-init, single NIC, static IP, qcow2 import);
  3. resizes the OS disk to the configured size;
  4. starts the VM;
  5. waits for SSH, uploads the local Omni checkout, and runs the base
     bootstrap (Docker, OpenCode, Omni helper install, global agents/skills).

No project container is created yet. Project configs are separate and will be
consumed by the next slice.

## VM config (project-agnostic)

- **Tracked example:** `config/omni-vm.example.json`
- **Operator files (not in the repo):** `~/.config/omni/omni-vm.json` (mode
  600), `~/.config/omni/providers.json` (mode 600), and
  `~/.config/omni/secrets/<slug>.env` (mode 600)
- **Provider example:** `config/omni-providers.example.json`
- **Schema:** `config/omni-vm.schema.json`
- **Config generator/validator:** `scripts/omni-config.py`

The operator file is machine-specific and is not committed. It may contain
paths, IPs, VMID, sizing, and a reference to an existing token secret file,
but **never** a raw token value.

### Generating operator configs

```bash
python3 scripts/omni-config.py init-vm              # interactive; writes ~/.config/omni/omni-vm.json
python3 scripts/omni-config.py init-project my-product  # generic project template
python3 scripts/omni-config.py validate             # VM config + all projects/*.json
```

`~/.config/omni/` is created with mode `700`; generated files use mode `600`.
`init-vm` refuses to overwrite without `--force`. `init-project` creates a
generic four-repo template; edit repository URLs/stack/ports afterward. No
secrets are written; token secret files stay separate and are referenced by
path or environment-variable name. The installer links `omni-config` in
`~/.local/bin/`.

### Generic example values

The tracked example uses documentation/placeholder values so anyone can
reproduce it. Your real homelab values belong in `~/.config/omni/omni-vm.json`.

| Field | Example value |
|---|---|
| provider | `proxmox` |
| node | `pve-node-01` |
| endpoint | `https://pve-node-01.example.net:8006/` |
| VM name / ID | `omni-01` / `200` |
| image | Debian 13 genericcloud (`debian-13-genericcloud-amd64.qcow2`) |
| OS disk | `100 GB` on `local-lvm` |
| import storage | `local` (content includes `import`) |
| CPU / RAM | `4` vCPU / `16384 MiB` |
| network | `vmbr0`, `192.0.2.10/24`, gateway/DNS `192.0.2.1` |
| cloud-init user | `debian` (Debian genericcloud default) |
| bootstrap | install Docker + OpenCode + Omni; no project references |

### Token handling

Secrets are read only in-process and are never printed or written by the tool:

- preferred: environment variable named by `proxmox.api_token_env`
  (default `PROXMOX_VE_API_TOKEN`);
- alternative: `proxmox.token_id` + `proxmox.token_secret_file` pointing to an
  operator-owned 0600 secret file (the secret is assembled with the token ID in
  memory).

Do not put raw tokens in `omni-vm.json`, shell history, cloud-init, or git.
The endpoint may come from `proxmox.endpoint_env` (default
`PROXMOX_VE_ENDPOINT`) or `proxmox.endpoint`.

## Owner-triggered commands

Run from the Omni repo checkout:

```bash
# 1. Local config/secrets-path validation (no network)
python3 scripts/omni-vm.py validate --config ~/.config/omni/omni-vm.json

# 2. Read-only Proxmox preflight (no changes)
python3 scripts/omni-vm.py plan --config ~/.config/omni/omni-vm.json

# 3. Owner-only create/start/bootstrap
python3 scripts/omni-vm.py apply --config ~/.config/omni/omni-vm.json
# or non-interactive, after reviewing the plan:
python3 scripts/omni-vm.py apply --config ~/.config/omni/omni-vm.json --yes
```

For a complete deployment (VM + provider/secrets/SSH sync + project
workspace/container), use the operator-side wrapper:

```bash
python3 scripts/omni-deploy.py \
  --vm-config ~/.config/omni/omni-vm.json \
  --project-config ~/.config/omni/projects/locateflow.json --yes
```

`omni-vm.py apply` alone does not install project secrets. `apply` refuses to
proceed if preflight fails (existing VMID, missing storage, missing node, API
error). `--no-bootstrap` skips the post-boot OpenCode/Omni
bootstrap. If the VM exists but bootstrap was interrupted, re-run only the
post-boot step:

```bash
python3 scripts/omni-vm.py bootstrap --config ~/.config/omni/omni-vm.json
```

`omni-vm` is also installed by `scripts/install.sh` as `~/.local/bin/omni-vm`.

## Bootstrap details

`scripts/omni-vm-bootstrap.sh` runs on the fresh VM as root via SSH (from the
`debian` user with sudo). It installs:

- base packages, `qemu-guest-agent`, and optionally `docker.io`;
- Tailscale package when `bootstrap.tailscale.enabled` is `true`. If
  `bootstrap.tailscale.auth_key_env` (an env var **name**) or
  `bootstrap.tailscale.auth_key_file` (operator-owned file) is set, the key is
  uploaded over SSH to a `600` temp file, `tailscale up --auth-key=file:<tmp>`
  (with `--ssh` unless `tailscale.ssh: false`) joins the tailnet during
  bootstrap, and the temp file is deleted; the key value never enters the
  config or command line. Without a key, the package is installed only;
- OpenCode via the configured official installer URL (no token needed here);
- the uploaded Omni checkout into `bootstrap.omni.target_dir`, runs
  `scripts/install.sh`, and copies `.opencode/agent` + `.opencode/skills` into
  the user's global `~/.config/opencode/` directories.

### Tailscale owner steps

Either configure an auth key and let bootstrap join the tailnet (preferred for
repeatable deploys):

1. Create a Tailscale auth key in the admin console (tagged; a single-use key
   works for one VM creation, so use a reusable key if you recreate VMs often).
   Store it outside the config, e.g. in `~/.config/omni/secrets/`.
2. Set `bootstrap.tailscale.enabled: true` and either
   `bootstrap.tailscale.auth_key_env: "TAILSCALE_AUTH_KEY"` (export the value
   before `apply`/`bootstrap`; fish: `set -gx TAILSCALE_AUTH_KEY …` or a
   mode-600 `~/.config/fish/conf.d/tailscale-env.fish`) or
   `bootstrap.tailscale.auth_key_file` (path to a `600` file).

Or without a key:

1. Install Tailscale on the workstation and sign in to your tailnet.
2. From the workstation over LAN: `ssh debian@<vm-ip>`, then
   `sudo tailscale up --ssh` and complete the browser login.

Then verify `tailscale status` and connect via MagicDNS, e.g.
`ssh debian@omni-01`. No public ports or router forwarding are required.

**`bootstrap.omni.path` consequence:** in `source: local` mode, `apply` uploads
whatever files exist at that path. Empty means the current repo root. If it
points to a worktree and that worktree is switched to another branch or removed,
the uploaded Omni files change or the upload fails; set it to a stable Omni
checkout before applying.

It contains **no project name, project repositories, model keys, or secrets**.
Model keys and `.omni-local` files are supplied later by the operator.

## Project config (separate)

Projects are separate files, not part of the VM spec. Generic example:
[`../config/projects/example-project.example.json`](../config/projects/example-project.example.json).

Operator project configs live at `~/.config/omni/projects/<slug>.json` and may
use arbitrary repository roles (for example LocateFlow's six-repo layout). No
secrets belong in project files. Project container/workspace provisioning is
handled by `scripts/omni-project.py` on the VM:

```bash
python3 scripts/omni-project.py validate --config ~/.config/omni/projects/<slug>.json
python3 scripts/omni-project.py plan     --config ~/.config/omni/projects/<slug>.json
python3 scripts/omni-project.py apply    --config ~/.config/omni/projects/<slug>.json --yes
```

It creates the workspace, clones/verifies repos, writes `.omni/*` and a
permissive project `opencode.json`, syncs `secrets.env_file` into
`.omni-local/env`, and starts the project Docker container. On the VM, launch
OpenCode with the project environment loaded. The VM bootstrap installs the environment-aware OpenCode wrapper at
`~/.opencode/bin/opencode` (PATH-first) and `/usr/local/bin/opencode`, so plain `opencode`
loads the nearest project `.omni-local/env` and runs a standalone server (as
does `omni-open`). This makes the paid 1M-context model available rather than
the ~200K free fallback:

```bash
cd /home/debian/workspace/locateflow
omni-open
```

Use the operator-side push script to populate secrets from your local
environment/file:

```bash
python3 scripts/omni-sync-env.py push \
  --project-config ~/.config/omni/projects/<slug>.json \
  --vm-config ~/.config/omni/omni-vm.json
```

The project config `secrets` block names `env_file` (remote path),
`source_file` (local operator secret file), `required_env`, `optional_env`,
and `ssh_keys` (local private-key paths; `.pub` siblings are included). Values
are streamed over SSH stdin and never printed; both the remote source file and
`.omni-local/env` are mode `600`; SSH key pairs are uploaded to
`.omni-local/ssh/`. The project container is recreated when the env content
changes.

Provider/model configuration lives in `~/.config/omni/providers.json` (OpenCode
Zen/Go + optional/manual MiMo providers, models, and 1M context limits), referenced by
`bootstrap.providers_file` in `omni-vm.json`; the bootstrap uploads it and
generates the VM's OpenCode config from it. The actual operator directory is
never committed. `omni-sync-env.py` writes both `OPENCODE_ZEN_API_KEY` and the
OpenCode 2.x `OPENCODE_API_KEY` alias so the built-in Zen provider
authenticates the paid models; plain `opencode` on the VM loads the nearest
project env through its wrapper.

The VM bootstrap installs a permissive OpenCode V2 profile
(`config/opencode-sandbox-permissions.json`): the ordered `permissions` array
allows normal shell/build/test commands; merges/pushes/deploys to `main`,
`prod`, or `release` and deploy commands remain `ask`; the deny list remains.
`external_directory` is allowed inside the dedicated VM sandbox. The bootstrap
also strips per-agent V1 `permission:` blocks because OpenCode appends agent
rules last (they would otherwise override the sandbox rules with `"*": "ask"`).

The generated config also sets:
- model `limit.context` / `limit.input` to `1,048,576` at the model maximum;
- compaction `auto: true`, `background: true`, `keep.tokens: 15000`,
  `buffer: "1%"` (compacts near the model limit);
- `warming` with `interval: "auto"` and `duration: "30 minutes"` to keep the
  prompt cache warm (periodic transient model requests may incur provider
  costs).

Branch protection/main deployment credentials remain the real security
boundary.

## Security and safety

- VM firewalls remain `firewall=0` on the VM NIC in this slice; configure
  UFW/firewall/Tailscale separately after the VM is up (owner action).
- Cloud-init config is sent through the Proxmox API (`ciuser`, `sshkeys`,
  `ipconfig0`, `nameserver`); no secrets are in cloud-init.
- The Proxmox SSH key is only used for post-boot bootstrap to the new VM;
  prefer an ssh-agent (`ssh.use_agent: true`) over a plaintext private key path.
- Snapshots/backups contain `.omni-local` secrets once projects are added;
  protect and rotate them.
- This tool does not create or modify Proxmox API tokens or ACLs.

## Verification

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/omni-vm.py scripts/omni-config.py
bash -n scripts/omni-vm-bootstrap.sh
bash -n scripts/install.sh
fish -n scripts/install.fish
python3 scripts/omni-config.py validate
python3 -m json.tool config/omni-vm.example.json >/dev/null
python3 -m json.tool config/omni-vm.schema.json >/dev/null
python3 -m json.tool config/projects/example-project.example.json >/dev/null
```
