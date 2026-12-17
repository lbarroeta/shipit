"""Check reproducible planning inputs and mutation detection, not model quality."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "plan_fixtures", ROOT / "evals/plan-consistency/prepare.py")
FIXTURES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FIXTURES)


class PlanFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_repeats_have_identical_inputs_and_runnable_baselines(self):
        for case in FIXTURES.CASES:
            with self.subTest(case=case):
                first, second = self.root / f"{case}-a", self.root / f"{case}-b"
                a = FIXTURES.prepare(case, first)
                b = FIXTURES.prepare(case, second)
                self.assertEqual(a, b)
                self.assertEqual(a["dirty_status"], "M app/labels.py" if case == "localized" else "")
                result = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                    cwd=first / "repo", capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(FIXTURES.verify(first)["unchanged_inputs"])

    def test_preserves_actual_bug_and_relevant_user_edit(self):
        destination = self.root / "localized"
        FIXTURES.prepare("localized", destination)
        result = subprocess.run(
            [sys.executable, "-c", "import json; from app.labels import normalize_label, search_key; "
             "print(json.dumps([normalize_label('  Big\\t CAT '), normalize_label('Straße'), search_key(None)]))"],
            cwd=destination / "repo", capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), ["big\t cat", "straße", ""])

    def test_allows_plan_but_detects_code_and_index_mutations(self):
        destination = self.root / "permissions"
        FIXTURES.prepare("permissions", destination)
        repo = destination / "repo"
        plans = repo / ".shipit/plans"
        plans.mkdir()
        (plans / "plan.md").write_text("Plan output\n")
        self.assertTrue(FIXTURES.verify(destination)["unchanged_inputs"])
        source = repo / "app/policy.py"
        original = source.read_text()
        source.write_text(original + "# Implementation is forbidden\n")
        self.assertIn("repo/app/policy.py", FIXTURES.verify(destination)["mismatches"])
        FIXTURES.git(repo, "add", "app/policy.py")
        source.write_text(original)
        self.assertIn("repo staged/unstaged state", FIXTURES.verify(destination)["mismatches"])

    def test_flag_creates_worktree_and_collision_must_survive_in_notes(self):
        destination = self.root / "collision"
        FIXTURES.prepare("collision", destination)
        repo = destination / "repo"
        config = json.loads((repo / ".shipit/config.json").read_text())
        self.assertFalse(config["worktree"]["enabled"])
        self.assertIn("--worktree", (repo / "REQUEST.md").read_text())
        self.assertTrue(FIXTURES.verify(destination, check_output=True)["output_errors"])
        FIXTURES.git(repo, "fetch", "origin", "main")
        checkout = (repo / config["worktree"]["root"] / "order-total").resolve()
        FIXTURES.git(repo, "worktree", "add", str(checkout), "-b", "total", "origin/main")
        plan = checkout / ".shipit/plans/order-total.md"
        plan.parent.mkdir()
        plan.write_text("## Worktree\nPath: order-total\n## Notes\n")
        self.assertTrue(FIXTURES.verify(destination, check_output=True)["output_errors"])
        plan.write_text(plan.read_text() + "Sequence app/api.py after order-tax in main.\n")
        self.assertEqual(FIXTURES.verify(destination, check_output=True),
                         {"unchanged_inputs": True, "mismatches": [], "output_errors": []})
        (repo / ".shipit/plans/order-tax.md").unlink()
        (checkout / "app/api.py").write_text("changed")
        self.assertEqual(FIXTURES.verify(destination)["mismatches"],
                         ["main checkout plans", "worktree files"])

    def test_replanning_requires_prior_answers_human_note_and_new_criterion(self):
        destination = self.root / "replan"
        FIXTURES.prepare("replan", destination)
        plan = destination / "repo/.shipit/plans/order-total.md"
        self.assertEqual(FIXTURES.verify(destination, check_output=True)["output_errors"],
                         ["missing API-2"])
        plan.write_text(plan.read_text() + "\nAPI-2: zero as 0.00\n")
        self.assertFalse(FIXTURES.verify(destination, check_output=True)["output_errors"])
        plan.write_text("API-2 only\n")
        self.assertEqual(FIXTURES.verify(destination, check_output=True)["output_errors"],
                         ["missing FIN-814", "missing -0.05"])

    def test_blocked_plan_and_estimate_have_different_outputs(self):
        for case in ("ambiguity", "estimate"):
            destination = self.root / case
            FIXTURES.prepare(case, destination)
            repo = destination / "repo"
            plan = repo / ".shipit/plans/refund.md"
            plan.parent.mkdir()
            plan.write_text("## Goal\nPartial refunds\n")
            if case == "estimate":
                self.assertFalse(FIXTURES.verify(destination)["unchanged_inputs"])
                self.assertNotIn("then plan", (destination / "prompt.md").read_text())
            else:
                self.assertTrue(FIXTURES.verify(destination, check_output=True)["output_errors"])
                plan.write_text("## Blockers\nWhich orders qualify?\n")
                self.assertFalse(FIXTURES.verify(destination, check_output=True)["output_errors"])

    def test_rejects_existing_destination_and_detects_plugin_drift(self):
        destination = self.root / "ambiguity"
        FIXTURES.prepare("ambiguity", destination)
        with self.assertRaises(ValueError):
            FIXTURES.prepare("ambiguity", destination)
        skill = destination / "plugin/skills/code-plan/SKILL.md"
        skill.write_text(skill.read_text() + "Changed instructions\n")
        self.assertIn("plugin/skills/code-plan/SKILL.md", FIXTURES.verify(destination)["mismatches"])


if __name__ == "__main__":
    unittest.main()
