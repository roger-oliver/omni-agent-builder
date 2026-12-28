"""Tests for scripts/omni-sync-env.py (offline)."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-sync-env.py"
SPEC = importlib.util.spec_from_file_location("omni_sync_env", SCRIPT)
assert SPEC and SPEC.loader
omni_sync_env = importlib.util.module_from_spec(SPEC)
sys.modules["omni_sync_env"] = omni_sync_env
SPEC.loader.exec_module(omni_sync_env)


class OmniSyncEnvTest(unittest.TestCase):
    def test_collect_from_process_and_file(self):
        project = {
            "project": "sample",
            "secrets": {
                "required_env": ["KIMI_API_KEY", "OPENCODE_ZEN_API_KEY", "GITHUB_TOKEN"],
                "optional_env": ["XIAOMI_MIMO_API_KEY"],
            },
        }
        with mock.patch.dict(os.environ, {
            "KIMI_API_KEY": "k",
            "OPENCODE_ZEN_API_KEY": "z",
            "GITHUB_TOKEN": "g",
        }, clear=True):
            values = omni_sync_env.collect_values(project, "process", None)
        self.assertEqual(set(values), {"KIMI_API_KEY", "OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY", "GITHUB_TOKEN"})
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "env"
            source.write_text("KIMI_API_KEY=k\nOPENCODE_ZEN_API_KEY=z\nGITHUB_TOKEN=g\nXIAOMI_MIMO_API_KEY=m\n")
            values = omni_sync_env.collect_values(project, "file", str(source))
            self.assertEqual(len(values), 5)
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(omni_sync_env.SyncError):
                omni_sync_env.collect_values(project, "process", None)

    def test_env_content_is_shell_safe_and_dry_run(self):
        content = omni_sync_env.env_content({"A": "value with space", "B": "plain"})
        self.assertIn(b"A='value with space'\n", content)
        self.assertIn(b"B=plain\n", content)
        project = {
            "project": "sample",
            "workspace": "~/workspace/sample",
            "secrets": {"env_file": "~/.config/omni/secrets/sample.env"},
        }
        vm = {
            "ssh": {"user": "debian", "known_hosts_path": "/tmp/omni-known"},
            "vm": {"network": {"ipv4": "192.0.2.10"}, "cloud_init": {"user": "debian"}},
        }
        secrets_file, workspace_env = omni_sync_env.push(
            project, vm, {"A": "value"}, dry_run=True
        )
        self.assertEqual(
            secrets_file, "/home/debian/.config/omni/secrets/sample.env"
        )
        self.assertEqual(workspace_env, "/home/debian/workspace/sample/.omni-local/env")


if __name__ == "__main__":
    unittest.main()
