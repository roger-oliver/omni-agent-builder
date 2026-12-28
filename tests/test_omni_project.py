"""Tests for scripts/omni-project.py (offline)."""
import importlib.util
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-project.py"
SPEC = importlib.util.spec_from_file_location("omni_project", SCRIPT)
assert SPEC and SPEC.loader
omni_project = importlib.util.module_from_spec(SPEC)
sys.modules["omni_project"] = omni_project
SPEC.loader.exec_module(omni_project)


def project_cfg(tmp: Path) -> dict:
    workspace = tmp / "workspace"
    return {
        "project": "sample",
        "name": "Sample",
        "workspace": str(workspace),
        "stack": {"backend": "rust", "frontend": "vue", "database": "postgres"},
        "repos": {
            "backend": {
                "ssh_url": "git@github.com:your-org/sample-backend.git",
                "local_path": "backend",
                "purpose": "backend",
            }
        },
        "tiers": {
            "t1": "opencode/deepseek-v4.1-flash",
            "t1_design": "opencode-go/minimax-m4",
            "t1_critic": "opencode-go/glm-5.4",
            "t2": "opencode/deepseek-v4.1-flash",
            "t3": "opencode/deepseek-v4.1-flash",
        },
        "container": {"enabled": False, "name": "omni-sample", "image": "debian:trixie-slim"},
    }


class OmniProjectTest(unittest.TestCase):
    def test_validate_and_plan(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = project_cfg(tmp)
            self.assertEqual(omni_project.validate_project(cfg), [])
            cfg_path = tmp / "sample.json"
            cfg_path.write_text(json.dumps(cfg))
            self.assertEqual(omni_project.cmd_plan(cfg, cfg_path), 0)

    def test_write_project_files_permissions_and_registry(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = project_cfg(tmp)
            workspace = Path(cfg["workspace"])
            cfg_path = tmp / "sample.json"
            cfg_path.write_text(json.dumps(cfg))
            omni_project.write_project_files(workspace, cfg, cfg_path)

            self.assertEqual(stat.S_IMODE((workspace / ".omni-local").stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((workspace / ".omni-local" / "ssh").stat().st_mode), 0o700)
            self.assertTrue((workspace / ".omni" / "orchestrator.config.json").is_file())
            self.assertTrue((workspace / ".omni" / "tiers.json").is_file())
            self.assertTrue((workspace / "opencode.json").is_file())
            oc = json.loads((workspace / "opencode.json").read_text())
            self.assertEqual(oc["default_agent"], "omni-orchestrator")
            self.assertNotIn("permission", oc)
            rules = {(r["action"], r["resource"]): r["effect"] for r in oc["permissions"]}
            self.assertEqual(rules[("shell", "*")], "allow")
            self.assertEqual(rules[("shell", "gh pr merge*")], "ask")
            self.assertEqual(rules[("shell", "sudo*")], "deny")
            self.assertIn("compaction", oc)
            self.assertIn("warming", oc)
            reg = json.loads((workspace / ".omni" / "orchestrator.config.json").read_text())
            self.assertIn("sample", reg["projects"])
            self.assertIn("backend", reg["projects"]["sample"]["repos"])

    def test_strip_agent_permissions_keeps_valid_frontmatter(self):
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            agent = directory / "demo.md"
            agent.write_text(
                "---\ndescription: Demo\nmodel: opencode/deepseek-v4.1-flash\n"
                "permission:\n  edit: ask\n  bash:\n    \"*\": ask\n"
                "---\n\nBody text\n"
            )
            omni_project.strip_agent_permissions(directory)
            text = agent.read_text()
            self.assertNotIn("permission:", text)
            self.assertIn("description: Demo", text)
            self.assertIn("\n---\n\nBody text", text)
            self.assertTrue(text.startswith("---\ndescription: Demo\n"))
            self.assertIn("model: opencode/deepseek-v4.1-flash\n---\n", text)

    def test_sync_env_copies_configured_secrets_file(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = project_cfg(tmp)
            workspace = Path(cfg["workspace"])
            source = tmp / "source.env"
            source.write_text("OPENCODE_API_KEY=dummy-oc\nOPENCODE_ZEN_API_KEY=dummy-zen\nGITHUB_TOKEN=dummy-gh\n")
            os.chmod(source, 0o600)
            cfg["secrets"] = {
                "env_file": str(source),
                "required_env": ["OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY", "GITHUB_TOKEN"],
                "optional_env": ["XIAOMI_MIMO_API_KEY"],
            }
            workspace.mkdir(parents=True)
            omni_project.sync_env_file(workspace, cfg)
            dest = workspace / ".omni-local" / "env"
            self.assertTrue(dest.is_file())
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)
            self.assertIn("OPENCODE_API_KEY=dummy-oc", dest.read_text())

            source.write_text("OPENCODE_API_KEY=only-one\n")
            with self.assertRaises(omni_project.ProjectError):
                omni_project.sync_env_file(workspace, cfg)

    def test_permission_template_has_human_gates(self):
        template = json.loads((ROOT / "config" / "opencode-sandbox-permissions.json").read_text())
        rules = {(r["action"], r["resource"]): r["effect"] for r in template["permissions"]}
        self.assertEqual(rules[("shell", "*")], "allow")
        self.assertEqual(rules[("shell", "git merge*main*")], "ask")
        self.assertEqual(rules[("shell", "gh pr merge*")], "ask")
        self.assertEqual(rules[("shell", "kubectl apply*")], "ask")
        self.assertEqual(rules[("shell", "rm -rf*")], "deny")
        self.assertEqual(template["compaction"]["buffer"], "1%")
        self.assertTrue(template["warming"])


if __name__ == "__main__":
    unittest.main()
