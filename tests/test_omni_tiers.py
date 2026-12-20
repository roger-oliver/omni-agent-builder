"""Tests for scripts/omni-set-tiers.py."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "omni-set-tiers.py"
SOURCE = ROOT / ".opencode" / "agent"
TIERS = {
    "t1": "kimi-code/k3.1-pro",
    "t2": "opencode/deepseek-v4.1-flash",
    "t3": "opencode/deepseek-v4.1-flash",
}


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def make_project(base: Path) -> Path:
    (base / ".omni").mkdir()
    (base / ".omni" / "tiers.json").write_text(json.dumps(TIERS))
    return base


class OmniSetTiersTest(unittest.TestCase):
    def test_apply_rewrites_42_agents_and_config(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            proc = run(str(project), "--source", str(SOURCE))
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

            agents = sorted((project / ".opencode" / "agent").glob("*.md"))
            self.assertEqual(len(agents), 42)
            models = {}
            for path in agents:
                model = next(
                    line.split(":", 1)[1].strip()
                    for line in path.read_text().splitlines()
                    if line.startswith("model: ")
                )
                models[model] = models.get(model, 0) + 1
            self.assertEqual(models, {
                "kimi-code/k3.1-pro": 14,
                "opencode/deepseek-v4.1-flash": 28,
            })

            config = json.loads((project / "opencode.json").read_text())
            self.assertEqual(config["model"], TIERS["t2"])
            self.assertEqual(config["small_model"], TIERS["t3"])

            check = run(str(project), "--source", str(SOURCE), "--check")
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)

    def test_check_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            proc = run(str(project), "--source", str(SOURCE))
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

            agent = project / ".opencode" / "agent" / "solution-architect.md"
            agent.write_text(agent.read_text().replace(
                "model: kimi-code/k3.1-pro", "model: opencode/deepseek-v4.1-flash", 1
            ))
            check = run(str(project), "--source", str(SOURCE), "--check")
            self.assertEqual(check.returncode, 1)
            self.assertIn("solution-architect", check.stdout)

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            proc = run(str(project), "--source", str(SOURCE), "--dry-run")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertFalse((project / ".opencode" / "agent").exists())
            self.assertFalse((project / "opencode.json").exists())

    def test_invalid_tiers_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            (project / ".omni" / "tiers.json").write_text(json.dumps({
                "t1": "not-a-provider-model", "t2": TIERS["t2"], "t3": TIERS["t3"]
            }))
            proc = run(str(project), "--source", str(SOURCE))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("tiers.t1", proc.stderr)


if __name__ == "__main__":
    unittest.main()
