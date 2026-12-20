"""Tests for scripts/omni-init.py (offline; no VM, clones, or port checks)."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-init.py"
AGENTS = ROOT / ".opencode" / "agent"


def answers(project: Path, **overrides) -> dict:
    data = {
        "product": "acme",
        "purpose": "Test project bootstrap",
        "stack": {"backend": "rust", "frontend": "vue", "database": "postgres"},
        "repos": {
            "decision_logs": "git@github.com:org/acme_decision_logs.git",
            "backend": "git@github.com:org/acme_backend.git",
            "frontend": "git@github.com:org/acme_frontend.git",
            "ui_design": "git@github.com:org/acme_ui_ux.git",
        },
        "provider": "local",
        "ports": {"range": "18100-18199", "prototype_http": 18100, "api": 18101},
        "deploy": {
            "dev": {
                "ssh_host": "dev.example.internal",
                "ssh_user": "deploy",
                "ssh_port": 22,
                "kube_context": "dev",
            },
            "prod": {
                "ssh_host": "prod.example.internal",
                "ssh_user": "deploy",
                "ssh_port": 22,
                "kube_context": "prod",
                "approval": "human",
            },
        },
        "tiers": {
            "t1": "kimi-code/k3.1-pro",
            "t2": "opencode/deepseek-v4.1-flash",
            "t3": "opencode/deepseek-v4.1-flash",
        },
        "execution_doc": "decision_logs/docs/execution/feature.md",
    }
    data.update(overrides)
    payload = project.parent / "answers.json"
    payload.write_text(json.dumps(data))
    return payload


def make_project(base: Path, secrets: bool = True, doc_text: str | None = None) -> Path:
    project = base / "project"
    project.mkdir()
    doc = project / "decision_logs" / "docs" / "execution" / "feature.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(doc_text or (
        "# Feature: test export\n\n"
        "## Scope\nImplement export.\n\n"
        "## Open Questions\nNone.\n"
    ))
    if secrets:
        secret_dir = project / ".omni-local"
        ssh_dir = secret_dir / "ssh"
        ssh_dir.mkdir(parents=True)
        os.chmod(secret_dir, 0o700)
        os.chmod(ssh_dir, 0o700)
        env = secret_dir / "env"
        env.write_text(
            "KIMI_API_KEY=dummy-kimi\n"
            "OPENCODE_ZEN_API_KEY=dummy-zen\n"
            "GITHUB_TOKEN=dummy-github\n"
            "XIAOMI_MIMO_API_KEY=dummy-mimo\n"
        )
        os.chmod(env, 0o600)
        private = ssh_dir / "id_test"
        private.write_text("dummy-private-key-material\n")
        os.chmod(private, 0o600)
        public = ssh_dir / "id_test.pub"
        public.write_text("ssh-ed25519 AAAA dummy\n")
    return project


def run(project: Path, answers_path: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable, str(SCRIPT), str(project),
            "--answers", str(answers_path),
            "--skip-vm", "--skip-repos", "--skip-ports",
            "--agents-source", str(AGENTS),
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


class OmniInitTest(unittest.TestCase):
    def test_dry_run_validates_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project = make_project(base)
            proc = run(project, answers(project))
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertFalse((project / ".omni").exists())
            self.assertFalse((project / "opencode.json").exists())
            self.assertFalse((project / ".opencode").exists())

    def test_apply_scaffolds_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project = make_project(base)
            proc = run(project, answers(project), "--apply")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

            for rel in (
                ".omni/project.yaml",
                ".omni/orchestrator.config.json",
                ".omni/repo-registry.schema.json",
                ".omni/tiers.json",
                "opencode.json",
            ):
                self.assertTrue((project / rel).is_file(), rel)

            manifest = (project / ".omni/project.yaml").read_text()
            self.assertIn('product: "acme"', manifest)
            self.assertIn("18100-18199", manifest)
            self.assertIn("ssh_host: \"dev.example.internal\"", manifest)
            self.assertIn("approval: \"human\"", manifest)

            registry = json.loads((project / ".omni/orchestrator.config.json").read_text())
            project_cfg = registry["projects"]["acme"]
            self.assertEqual(set(project_cfg["repos"]), {
                "decision_logs", "backend", "frontend", "ui_design"
            })
            self.assertEqual(
                project_cfg["repos"]["ui_design"]["local_path"], str(project / "ui_ux")
            )
            self.assertTrue(project_cfg["github"]["auto_merge_to_develop"])
            self.assertTrue(project_cfg["github"]["human_approval_required_for_main"])

            tiers = json.loads((project / ".omni/tiers.json").read_text())
            self.assertEqual(tiers["t1"], "kimi-code/k3.1-pro")

            config = json.loads((project / "opencode.json").read_text())
            self.assertEqual(config["model"], "opencode/deepseek-v4.1-flash")
            self.assertEqual(config["small_model"], "opencode/deepseek-v4.1-flash")
            self.assertIn("bash", config["permission"])
            self.assertIn("external_directory", config["permission"])

            agents = sorted((project / ".opencode" / "agent").glob("*.md"))
            self.assertEqual(len(agents), 42)
            kimi = sum(1 for a in agents if "model: kimi-code/k3.1-pro" in a.read_text())
            deepseek = sum(
                1 for a in agents if "model: opencode/deepseek-v4.1-flash" in a.read_text()
            )
            self.assertEqual((kimi, deepseek), (14, 28))

            # operator secrets must remain untouched and private
            self.assertEqual(stat.S_IMODE((project / ".omni-local").stat().st_mode), 0o700)
            self.assertEqual(
                stat.S_IMODE((project / ".omni-local" / "env").stat().st_mode), 0o600
            )
            self.assertIn("dummy-kimi", (project / ".omni-local" / "env").read_text())

    def test_missing_secrets_fails_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project = make_project(base, secrets=False)
            proc = run(project, answers(project), "--apply")
            self.assertEqual(proc.returncode, 1)
            self.assertIn(".omni-local", proc.stdout + proc.stderr)
            self.assertFalse((project / ".omni").exists())
            self.assertFalse((project / "opencode.json").exists())

    def test_open_questions_block_execution_doc(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project = make_project(
                base,
                doc_text=(
                    "# Feature: test export\n\n"
                    "## Open Questions\n- Which export format?\n"
                ),
            )
            proc = run(project, answers(project), "--apply")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Open Questions", proc.stdout + proc.stderr)
            self.assertFalse((project / ".omni").exists())

    def test_invalid_repo_url_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project = make_project(base)
            bad = answers(project)
            data = json.loads(bad.read_text())
            data["repos"]["backend"] = "https://example.com/backend.git"
            bad.write_text(json.dumps(data))
            proc = run(project, bad, "--apply")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("valid git URL", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
