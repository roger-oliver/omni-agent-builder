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
- **Operator file (not in the repo):** `~/.config/omni/omni-vm.json` (mode 600)
- **Schema:** `config/omni-vm.schema.json`

The operator file is machine-specific and is not committed. It may contain
paths, IPs, VMID, sizing, and a reference to an existing token secret file,
but **never** a raw token value.

### Example fields for the owner's VM

| Field | Value |
|---|---|
| provider | `proxmox` |
| node | `pve-01-xeon` (`192.168.69.121`) |
| endpoint | `https://192.168.69.121:8006/` |
| VM name / ID | `omni-01` / `211` |
| image | Debian 13 genericcloud (`debian-13-genericcloud-amd64.qcow2`) |
| OS disk | `500 GB` on `local-lvm-sdc` |
| import storage | `local` (content includes `import`) |
| CPU / RAM | `8` vCPU / `32768 MiB` |
| network | `vmbr0`, `192.168.69.147/24`, gateway/DNS `192.168.69.1` |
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

`apply` refuses to proceed if preflight fails (existing VMID, missing storage,
missing node, API error). `--no-bootstrap` skips the post-boot OpenCode/Omni
bootstrap. `omni-vm` is also installed by `scripts/install.sh` as
`~/.local/bin/omni-vm`.

## Bootstrap details

`scripts/omni-vm-bootstrap.sh` runs on the fresh VM as root via SSH (from the
`debian` user with sudo). It installs:

- base packages, `qemu-guest-agent`, and optionally `docker.io`;
- OpenCode via the configured official installer URL (no token needed here);
- the uploaded Omni checkout into `bootstrap.omni.target_dir`, runs
  `scripts/install.sh`, and copies `.opencode/agent` + `.opencode/skills` into
  the user's global `~/.config/opencode/` directories.

It contains **no project name, project repositories, model keys, or secrets**.
Model keys and `.omni-local` files are supplied later by the operator.

## Project config (separate)

Projects are separate files, not part of the VM spec. Example:
[`../config/projects/locateflow.example.json`](../config/projects/locateflow.example.json).

The example keeps LocateFlow's existing six-repo layout and contains no
secrets. Project container/workspace provisioning will consume these files in
the next slice; it is not part of VM provisioning.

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
bash -n scripts/omni-vm-bootstrap.sh
bash -n scripts/install.sh
fish -n scripts/install.fish
python3 -m json.tool config/omni-vm.example.json >/dev/null
python3 -m json.tool config/omni-vm.schema.json >/dev/null
python3 -m json.tool config/projects/locateflow.example.json >/dev/null
```
