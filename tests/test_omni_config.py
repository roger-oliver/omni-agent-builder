"""Tests for scripts/omni-config.py (offline)."""
import argparse
import importlib.util
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-config.py"
SPEC = importlib.util.spec_from_file_location("omni_config", SCRIPT)
assert SPEC and SPEC.loader
omni_config = importlib.util.module_from_spec(SPEC)
sys.modules["omni_config"] = omni_config
SPEC.loader.exec_module(omni_config)


def make_vm_defaults(tmp: Path) -> dict:
    pub = tmp / "id_test.pub"
    pub.write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey test@example\n")
    cfg = omni_config.default_vm_config()
    cfg["vm"]["cloud_init"]["ssh_public_key_path"] = str(pub)
    cfg["ssh"]["public_key_path"] = str(pub)
    cfg["ssh"]["private_key_path"] = str(tmp / "id_test")
    return cfg


class OmniConfigTest(unittest.TestCase):
    def test_default_vm_config_is_project_agnostic(self):
        cfg = omni_config.default_vm_config()
        text = json.dumps(cfg).lower()
        self.assertNotIn("locateflow", text)
        self.assertNotIn("192.168.69", text)
        self.assertNotIn("pve-01-xeon", text)
        self.assertEqual(cfg["vm"]["name"], "omni-01")

    def test_init_project_creates_generic_config(self):
        with tempfile.TemporaryDirectory() as td:
            projects = Path(td) / "projects"
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "init-project", "my-product",
                 "--projects-dir", str(projects)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            path = projects / "my-product.json"
            self.assertTrue(path.is_file())
            self.assertEqual(stat.S_IMODE(projects.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            data = json.loads(path.read_text())
            self.assertEqual(data["project"], "my-product")
            self.assertNotIn("locateflow", json.dumps(data).lower())
            again = subprocess.run(
                [sys.executable, str(SCRIPT), "init-project", "my-product",
                 "--projects-dir", str(projects)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(again.returncode, 1)

    def test_init_vm_interactive_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            defaults = make_vm_defaults(tmp)
            path = tmp / "omni-vm.json"
            ns = argparse.Namespace(config=str(path), force=False)
            with mock.patch("builtins.input", return_value=""):
                rc = omni_config.cmd_init_vm(ns, defaults=defaults)
            self.assertEqual(rc, 0)
            self.assertTrue(path.is_file())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            data = json.loads(path.read_text())
            self.assertEqual(data["vm"]["name"], "omni-01")
            self.assertIn("tailscale", data["bootstrap"])

    def test_validate_vm_and_projects(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            vm_path = tmp / "omni-vm.json"
            vm_path.write_text(json.dumps(make_vm_defaults(tmp)))
            projects = tmp / "projects"
            projects.mkdir()
            (projects / "p.json").write_text(
                json.dumps(omni_config.default_project_config("p"))
            )
            ns = argparse.Namespace(config=str(vm_path), projects_dir=str(projects))
            self.assertEqual(omni_config.cmd_validate(ns), 0)
            (projects / "p.json").write_text(json.dumps({"project": "p"}))
            self.assertEqual(omni_config.cmd_validate(ns), 1)


if __name__ == "__main__":
    unittest.main()
