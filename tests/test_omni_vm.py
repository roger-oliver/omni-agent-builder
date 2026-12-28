"""Tests for scripts/omni-vm.py (offline; no Proxmox calls)."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-vm.py"
SPEC = importlib.util.spec_from_file_location("omni_vm", SCRIPT)
assert SPEC and SPEC.loader
omni_vm = importlib.util.module_from_spec(SPEC)
sys.modules["omni_vm"] = omni_vm
SPEC.loader.exec_module(omni_vm)


def make_cfg(tmp: Path) -> dict:
    pub = tmp / "id_test.pub"
    pub.write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey test@example\n")
    return {
        "provider": "proxmox",
        "proxmox": {
            "endpoint": "https://192.168.69.121:8006/",
            "api_token_env": "TEST_PROXMOX_TOKEN",
            "insecure": True,
            "node": "pve-01-xeon",
        },
        "vm": {
            "name": "omni-01",
            "vm_id": 211,
            "image": {
                "url": "https://example.invalid/debian-13-genericcloud-amd64.qcow2",
                "filename": "debian-13-genericcloud-amd64.qcow2",
            },
            "storage": "local-lvm-sdc",
            "import_storage": "local",
            "cores": 8,
            "memory_mb": 32768,
            "disk_gb": 500,
            "bridge": "vmbr0",
            "network": {
                "ipv4": "192.168.69.147",
                "prefix": 24,
                "gateway": "192.168.69.1",
                "dns": ["192.168.69.1"],
            },
            "cloud_init": {"user": "debian", "ssh_public_key_path": str(pub)},
            "agent": True,
            "onboot": True,
            "tags": ["omni", "base"],
        },
        "ssh": {"user": "debian", "port": 22, "use_agent": True,
                "public_key_path": str(pub)},
        "bootstrap": {
            "enabled": True,
            "user": "debian",
            "docker": True,
            "workspace_root": "/home/debian/workspace",
            "extra_packages": [],
            "opencode": {"install_url": "https://opencode.ai/install", "version": None},
            "omni": {"source": "local", "target_dir": "/home/debian/omni-agent-builder"},
        },
    }


class FakeClient:
    def __init__(self, image_present=False, vm_exists=False):
        self.calls = []
        self.image_present = image_present
        self.vm_exists = vm_exists

    def get(self, path, params=None):
        self.calls.append(("GET", path, params))
        if path == "/version":
            return {"version": "9.2.32"}
        if path == "/nodes":
            return [{"node": "omni-node"}]
        if path == "/cluster/resources":
            return [{"vmid": 211, "name": "existing", "node": "omni-node"}] if self.vm_exists else []
        if path == "/nodes/omni-node/storage":
            return [
                {"storage": "local-lvm-sdc", "active": 1, "content": "images,rootdir"},
                {"storage": "local", "active": 1, "content": "snippets,iso,import"},
            ]
        if path == "/nodes/omni-node/storage/local/content":
            if self.image_present:
                return [{"volid": "local:import/debian-13-genericcloud-amd64.qcow2"}]
            return []
        if path.startswith("/nodes/omni-node/tasks/"):
            return {"status": "stopped", "exitstatus": "OK"}
        raise AssertionError(f"unexpected GET {path}")

    def post(self, path, data=None):
        self.calls.append(("POST", path, data))
        if path == "/nodes/omni-node/storage/local/download-url":
            return "UPID:download"
        if path == "/nodes/omni-node/qemu":
            return "UPID:create"
        if path.endswith("/status/start"):
            return "UPID:start"
        raise AssertionError(f"unexpected POST {path}")

    def put(self, path, data=None):
        self.calls.append(("PUT", path, data))
        if path.endswith("/resize"):
            return "UPID:resize"
        raise AssertionError(f"unexpected PUT {path}")

    def wait_task(self, node, upid, timeout=3600):
        self.calls.append(("WAIT", node, upid))


class OmniVmTest(unittest.TestCase):
    def test_validate_config_passes(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            self.assertEqual(omni_vm.validate_config(cfg), [])

    def test_validate_config_tailscale(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["bootstrap"]["tailscale"] = {
                "enabled": True,
                "install_url": "https://tailscale.com/install.sh",
            }
            self.assertEqual(omni_vm.validate_config(cfg), [])
            cfg["bootstrap"]["tailscale"]["install_url"] = "not-a-url"
            errors = omni_vm.validate_config(cfg)
            self.assertTrue(any("tailscale.install_url" in e for e in errors))

    def test_validate_config_tailscale_auth_key(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = make_cfg(tmp)
            cfg["bootstrap"]["tailscale"] = {"enabled": True, "auth_key_env": "TS_AUTHKEY"}
            self.assertEqual(omni_vm.validate_config(cfg), [])
            cfg["bootstrap"]["tailscale"]["auth_key_env"] = "not a name"
            self.assertTrue(any("auth_key_env" in e for e in omni_vm.validate_config(cfg)))
            cfg["bootstrap"]["tailscale"] = {"enabled": True, "ssh": "yes"}
            self.assertTrue(any("tailscale.ssh" in e for e in omni_vm.validate_config(cfg)))
            cfg["bootstrap"]["tailscale"] = {
                "enabled": True,
                "auth_key_file": str(tmp / "missing.key"),
            }
            self.assertTrue(any("auth_key_file" in e for e in omni_vm.validate_config(cfg)))
            cfg["bootstrap"]["tailscale"] = {"enabled": False, "auth_key_env": "TS_AUTHKEY"}
            self.assertTrue(
                any("requires bootstrap.tailscale.enabled" in e for e in omni_vm.validate_config(cfg))
            )

    def test_resolve_tailscale_auth_key(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = make_cfg(tmp)
            cfg["bootstrap"]["tailscale"] = {"enabled": True, "auth_key_env": "TEST_TS_AUTH_KEY"}
            env = {k: v for k, v in os.environ.items() if k != "TEST_TS_AUTH_KEY"}
            with mock.patch.dict(os.environ, {"TEST_TS_AUTH_KEY": "tskey-env-value"}, clear=False):
                self.assertEqual(omni_vm.resolve_tailscale_auth_key(cfg), "tskey-env-value")
            with mock.patch.dict(os.environ, env, clear=True):
                with self.assertRaises(omni_vm.ConfigError):
                    omni_vm.resolve_tailscale_auth_key(cfg)
            keyfile = tmp / "ts.key"
            keyfile.write_text("tskey-file-value\n")
            cfg["bootstrap"]["tailscale"] = {"enabled": True, "auth_key_file": str(keyfile)}
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(omni_vm.resolve_tailscale_auth_key(cfg), "tskey-file-value")
            cfg["bootstrap"]["tailscale"] = {"enabled": False}
            self.assertIsNone(omni_vm.resolve_tailscale_auth_key(cfg))
            cfg["bootstrap"]["tailscale"] = {"enabled": True}
            self.assertIsNone(omni_vm.resolve_tailscale_auth_key(cfg))

    def test_plan_mentions_tailscale_auth_key_env_without_value(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["proxmox"]["node"] = "omni-node"
            cfg["bootstrap"]["tailscale"] = {
                "enabled": True,
                "auth_key_env": "TEST_TS_AUTH_KEY",
                "ssh": True,
            }
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"TEST_TS_AUTH_KEY": "tskey-auth-secret-value"}, clear=False), \
                 contextlib.redirect_stdout(buf):
                rc = omni_vm.cmd_plan(cfg, client=FakeClient())
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("TEST_TS_AUTH_KEY", out)
            self.assertNotIn("tskey-auth-secret-value", out)

    def test_bootstrap_tailscale_auth_key_upload_and_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = make_cfg(tmp)
            cfg["bootstrap"]["omni"] = {
                "source": "local",
                "path": str(tmp),
                "target_dir": "/home/debian/omni-agent-builder",
            }
            cfg["bootstrap"]["tailscale"] = {
                "enabled": True,
                "auth_key_env": "TEST_TS_AUTH_KEY",
                "ssh": True,
            }
            calls = []

            class _Proc:
                stdout = b""
                stderr = b""

            def fake_ssh_run(cfg_, host_, command, input_bytes=None, timeout=1800):
                calls.append((command, input_bytes))
                return _Proc()

            key = "tskey-auth-secret-value"
            with mock.patch.dict(os.environ, {"TEST_TS_AUTH_KEY": key}, clear=False), \
                 mock.patch.object(omni_vm, "ssh_run", side_effect=fake_ssh_run):
                omni_vm.bootstrap_vm(cfg, "192.168.69.147", repo_root=tmp)
            # the key travels only as stdin to the upload step, never in argv
            self.assertFalse(any(key in c[0] for c in calls))
            uploads = [c for c in calls if c[1] and key.encode() in c[1]]
            self.assertEqual(len(uploads), 1)
            self.assertIn("chmod 600", uploads[0][0])
            self.assertIn("tailscale-authkey", uploads[0][0])
            boot_calls = [c for c in calls if c[0].startswith("sudo -n bash -s --")]
            self.assertEqual(len(boot_calls), 1)
            self.assertIn("--tailscale-auth-key-file", boot_calls[0][0])
            self.assertIn("--tailscale-ssh true", boot_calls[0][0])
            self.assertTrue(calls[-1][0].startswith("rm -f"))
            self.assertIn("tailscale-authkey", calls[-1][0])

    def test_validate_config_rejects_bad_ip_and_disk(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["vm"]["network"]["ipv4"] = "999.1.2.3"
            errors = omni_vm.validate_config(cfg)
            self.assertTrue(any("ipv4" in e for e in errors))
            cfg = make_cfg(Path(td))
            cfg["vm"]["disk_gb"] = 0
            errors = omni_vm.validate_config(cfg)
            self.assertTrue(any("disk_gb" in e for e in errors))

    def test_proxmox_client_uses_api2_json_base(self):
        client = omni_vm.ProxmoxClient("https://192.168.69.121:8006/", "dummy-token")
        self.assertEqual(client.endpoint, "https://192.168.69.121:8006/api2/json")

    def test_resolve_token_env_and_file(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = make_cfg(tmp)
            with mock.patch.dict(os.environ, {"TEST_PROXMOX_TOKEN": "env-token"}, clear=False):
                self.assertEqual(omni_vm.resolve_token(cfg), "env-token")
            secret = tmp / "token"
            secret.write_text("file-secret\n")
            secret.chmod(0o600)
            env = {k: v for k, v in os.environ.items() if k != "TEST_PROXMOX_TOKEN"}
            with mock.patch.dict(os.environ, env, clear=True):
                cfg["proxmox"]["token_id"] = "tofu@pve!i1"
                cfg["proxmox"]["token_secret_file"] = str(secret)
                self.assertEqual(omni_vm.resolve_token(cfg), "tofu@pve!i1=file-secret")

    def test_preflight_and_plan(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["proxmox"]["node"] = "omni-node"
            client = FakeClient()
            info, errors = omni_vm.preflight(client, cfg)
            self.assertEqual(errors, [])
            self.assertFalse(info["vm_exists"])
            self.assertFalse(info["image_present"])
            self.assertIn("local-lvm-sdc", info["storages"])
            rc = omni_vm.cmd_plan(cfg, client=client)
            self.assertEqual(rc, 0)
            self.assertTrue(any(c[0] == "GET" and c[1] == "/version" for c in client.calls))
            self.assertFalse(any(c[0] in ("POST", "PUT") for c in client.calls))

    def test_preflight_detects_existing_vmid(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["proxmox"]["node"] = "omni-node"
            client = FakeClient(vm_exists=True)
            _info, errors = omni_vm.preflight(client, cfg)
            self.assertTrue(any("211" in e for e in errors))

    def test_apply_calls_proxmox_api_in_order(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["proxmox"]["node"] = "omni-node"
            client = FakeClient()
            with mock.patch.object(omni_vm, "wait_for_ssh"), \
                 mock.patch.object(omni_vm, "bootstrap_vm") as boot:
                omni_vm.apply_vm(client, cfg, "192.168.69.147", skip_bootstrap=False)
                boot.assert_called_once()

            methods = [c[0] for c in client.calls]
            self.assertIn("POST", methods)
            self.assertIn("PUT", methods)
            create_calls = [c for c in client.calls if c[0] == "POST" and c[1] == "/nodes/omni-node/qemu"]
            self.assertEqual(len(create_calls), 1)
            data = create_calls[0][2]
            self.assertEqual(data["vmid"], 211)
            self.assertEqual(data["memory"], 32768)
            self.assertEqual(data["cores"], 8)
            self.assertEqual(data["ciuser"], "debian")
            self.assertIn("import-from=local:import/debian-13-genericcloud-amd64.qcow2", data["scsi0"])
            self.assertEqual(data["ipconfig0"], "ip=192.168.69.147/24,gw=192.168.69.1")
            self.assertIn("debian-13-genericcloud-amd64.qcow2", data["scsi0"])
            resize_calls = [c for c in client.calls if c[0] == "PUT" and c[1].endswith("/resize")]
            self.assertEqual(resize_calls[0][2], {"disk": "scsi0", "size": "500G"})

    def test_apply_skips_download_when_image_present(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = make_cfg(Path(td))
            cfg["proxmox"]["node"] = "omni-node"
            client = FakeClient(image_present=True)
            with mock.patch.object(omni_vm, "wait_for_ssh"), \
                 mock.patch.object(omni_vm, "bootstrap_vm"):
                omni_vm.apply_vm(client, cfg, "192.168.69.147", skip_bootstrap=False)
            downloads = [c for c in client.calls if c[0] == "POST" and c[1].endswith("/download-url")]
            self.assertEqual(downloads, [])

    def test_repo_tar_excludes_git_and_secrets_dir(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "scripts").mkdir()
            (repo / "scripts" / "a.sh").write_text("echo ok\n")
            (repo / ".git").mkdir()
            (repo / ".git" / "config").write_text("[core]\n")
            (repo / ".omni-local").mkdir()
            (repo / ".omni-local" / "env").write_text("DUMMY=x\n")
            data = omni_vm.make_repo_tar(repo)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                names = set(tar.getnames())
            self.assertIn("scripts/a.sh", names)
            self.assertNotIn(".git/config", names)
            self.assertNotIn(".omni-local/env", names)

    def test_example_and_bootstrap_are_project_agnostic(self):
        example = json.loads((ROOT / "config" / "omni-vm.example.json").read_text())
        self.assertEqual(example["vm"]["name"], "omni-01")
        self.assertEqual(example["vm"]["disk_gb"], 100)
        example_text = json.dumps(example).lower()
        self.assertNotIn("locateflow", example_text)
        self.assertNotIn("192.168.69", example_text)
        self.assertNotIn("pve-01-xeon", example_text)
        bootstrap = (ROOT / "scripts" / "omni-vm-bootstrap.sh").read_text().lower()
        self.assertNotIn("locateflow", bootstrap)
        self.assertNotIn("locateflow_project", bootstrap)
        project_example = json.loads(
            (ROOT / "config" / "projects" / "example-project.example.json").read_text()
        )
        self.assertEqual(project_example["project"], "example-product")
        self.assertNotIn("locateflow", json.dumps(project_example).lower())


if __name__ == "__main__":
    unittest.main()
