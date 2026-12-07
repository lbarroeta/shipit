"""Exercise workspace detection, gates and isolation lint against disposable Git repositories."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / "skills/workspace/scripts/workspace_state.py"
PARENT_KEY = "github-issues:acme/parent:7"
API_KEY = "github-issues:acme/api:41"


class WorkspaceStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "shop"
        self.root.mkdir()
        for name in ("backend", "frontend", "infra"):
            self.repo(name)
        self.git("backend", "remote", "add", "origin", "git@github.com:acme/api-server.git")

    def repo(self, name):
        path = self.root / name
        path.mkdir()
        self.git(name, "init", "--initial-branch=main")
        self.git(name, "config", "user.email", "fixture@example.invalid")
        self.git(name, "config", "user.name", "Fixture")
        self.git(name, "config", "commit.gpgsign", "false")
        (path / ".shipit").mkdir()
        (path / ".shipit/config.json").write_text("{}")
        self.git(name, "add", ".")
        self.git(name, "commit", "-m", "Fixture")

    def git(self, name, *args):
        return subprocess.check_output(["git", "-C", str(self.root / name), *args], text=True,
                                       stderr=subprocess.DEVNULL).strip()

    def call(self, *args, success=True, root=None):
        result = subprocess.run([sys.executable, str(HELPER), args[0], "--root", str(root or self.root), *args[1:]],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def init(self):
        return self.call("init", "--language", "es", "--consumes", "frontend=backend")

    def feature(self, **overrides):
        tasks = [{"id": "B1", "repo": "backend", "issue": API_KEY, "requirement": "r"},
                 {"id": "F1", "repo": "frontend", "depends_on": ["B1"], "requirement": "r"}]
        path = self.root.parent / "feature.json"
        path.write_text(json.dumps({"source": {"mode": "split", "issue": PARENT_KEY}, "contract": "c",
                                    "tasks": tasks, **overrides}))
        self.init()
        return self.call("feature", "create", "--slug", "book", "--file", str(path))

    def run_state(self, repo, key, stage, **extra):
        common = Path(self.git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        name = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
        (common / "shipit/runs" / name).mkdir(parents=True)
        (common / "shipit/runs" / name / "state.json").write_text(json.dumps({"issue_key": key, "stage": stage, **extra}))

    def record_outcome(self, task, **extra):
        outcome = self.root.parent / "outcome.json"
        outcome.write_text(json.dumps({"sha": "abc", "pr": "u", **extra}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", task, "--outcome-file", str(outcome))

    def lint(self, text, repo="frontend", success=True):
        draft = self.root.parent / "draft.md"
        draft.write_text(text)
        return self.call("lint", "--repo", repo, "--file", str(draft), success=success)

    def test_detect_counts_child_repos_and_ignores_worktrees(self):
        self.assertEqual([r["name"] for r in self.call("detect")["repos"]], ["backend", "frontend", "infra"])
        self.git("backend", "worktree", "add", str(self.root / "worktrees/backend-x"), "-b", "x")
        self.git("backend", "worktree", "add", str(self.root / "linked"), "-b", "y")
        found = self.call("detect")
        self.assertTrue(found["workspace"])
        self.assertEqual([r["name"] for r in found["repos"]], ["backend", "frontend", "infra"])

    def test_detect_needs_two_repos_and_not_a_git_root(self):
        solo = Path(self.temp.name) / "solo"
        (solo / "only").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(solo / "only")], check=True)
        self.assertFalse(self.call("detect", root=solo)["workspace"])
        empty = Path(self.temp.name) / "empty"
        empty.mkdir()
        self.assertEqual(self.call("detect", root=empty)["repos"], [])
        self.assertEqual(self.call("detect", root=self.root / "backend")["reason"], "root is a git repo")

    def test_init_reports_child_without_config_and_writes_the_rest(self):
        (self.root / "infra/.shipit/config.json").unlink()
        result = self.init()
        self.assertEqual([r["ok"] for r in result["repos"]], [True, True, False])
        saved = json.loads((self.root / ".shipit-workspace/workspace.json").read_text())
        self.assertEqual([r["name"] for r in saved["repos"]], ["backend", "frontend"])
        self.assertEqual(saved["language"], {"plan": "es", "task": "es"})
        self.assertEqual(saved["repos"][1]["consumes"], ["backend"])

    def test_init_writes_nothing_when_fewer_than_two_repos_are_valid(self):
        for name in ("infra", "frontend"):
            (self.root / name / ".shipit/config.json").unlink()
        self.call("init", success=False)
        self.assertFalse((self.root / ".shipit-workspace").exists())

    def test_next_respects_the_gate_with_run_state(self):
        self.feature()
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["action"], rows["F1"]["action"]), ("run", "wait"))
        self.run_state("backend", API_KEY, "review")
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["stage"], rows["F1"]["unmet"]), ("review", ["B1"]))
        self.run_state("backend", "other", "qa")  # another card's run never opens the gate
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "wait")

    def test_next_opens_downstream_at_qa_and_publishes_after_a_draft(self):
        self.feature()
        self.run_state("backend", API_KEY, "qa")
        self.record_outcome("B1")
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["action"], rows["F1"]["action"]), ("delivered", "create-ticket"))
        self.call("feature", "set-draft", "--slug", "book", "--task", "F1", "--draft", "draft.md")
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "publish-ticket")
        self.call("feature", "set-issue", "--slug", "book", "--task", "F1", "--issue", "github-issues:acme/web:3")
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "run")

    def test_a_delivered_run_without_an_outcome_is_collected_before_downstream_opens(self):
        self.feature()
        self.run_state("backend", API_KEY, "qa")
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["action"], rows["F1"]["action"], rows["F1"]["unmet"]), ("collect-outcome", "wait", ["B1"]))
        self.record_outcome("B1")
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "create-ticket")

    def test_an_outcome_of_an_older_delivery_is_collected_again(self):
        self.feature()
        self.run_state("backend", API_KEY, "qa", validated_tree="t1")
        self.record_outcome("B1", revision="t1")
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["action"], rows["F1"]["action"]), ("delivered", "create-ticket"))
        self.record_outcome("B1", revision="t0")  # the run was repaired since: stale
        rows = {r["id"]: r for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual((rows["B1"]["action"], rows["F1"]["action"]), ("collect-outcome", "wait"))
        self.record_outcome("B1")  # no revision recorded while the run has one: also stale
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][0]["action"], "collect-outcome")

    def test_feature_create_needs_string_ids_and_valid_outcomes(self):
        self.init()
        path = self.root.parent / "v.json"
        for tasks in ([{"id": 1, "repo": "backend"}], [{"id": "", "repo": "backend"}],
                      [{"id": "B1", "repo": "backend", "outcome": {"provides": ["POST /bookings"]}}],
                      [{"id": "B1", "repo": "backend", "outcome": {"sha": "a", "pr": "u", "revision": ""}}]):
            path.write_text(json.dumps({"tasks": tasks}))
            self.call("feature", "create", "--slug", "v", "--file", str(path), success=False)
        path.write_text(json.dumps({"tasks": [{"id": "B1", "repo": "backend", "outcome": {"sha": "a", "pr": "u"}}]}))
        self.call("feature", "create", "--slug", "v", "--file", str(path))

    def test_feature_stores_need_and_requirements_as_non_empty_strings(self):
        tasks = [{"id": "B1", "repo": "backend", "requirement": "Expose slots"}]
        path = self.root.parent / "n.json"
        self.init()
        for slug, extra, success in (("a", {"need": "Book a slot"}, True), ("b", {"need": ""}, False), ("c", {"need": 3}, False)):
            path.write_text(json.dumps({"source": {"mode": "need"}, "tasks": tasks, **extra}))
            self.call("feature", "create", "--slug", slug, "--file", str(path), success=success)
        path.write_text(json.dumps({"tasks": [{"id": "B1", "repo": "backend", "requirement": ""}]}))
        self.call("feature", "create", "--slug", "r", "--file", str(path), success=False)
        # `need` mode needs the need; `need` and `split` need every requirement; `tickets` may omit both.
        for slug, mode, body, success in (
                ("d", "need", {"tasks": tasks}, False), ("e", "split", {"tasks": [{"id": "B1", "repo": "backend"}]}, False),
                ("f", "tickets", {"tasks": [{"id": "B1", "repo": "backend"}]}, True)):
            path.write_text(json.dumps({"source": {"mode": mode}, **body}))
            self.call("feature", "create", "--slug", slug, "--file", str(path), success=success)
        # The shipped template, untouched, is rejected.
        template = Path(__file__).resolve().parents[1] / "skills/workspace/assets/feature.json"
        self.call("feature", "create", "--slug", "t", "--file", str(template), success=False)

    def test_lint_blocks_the_adapter_free_parent_key_and_dotted_names_are_whole_tokens(self):
        self.feature(source={"mode": "split", "issue": "github-issues:acme/product:7"})
        self.assertIn("issue key", [b["rule"] for b in self.lint("See acme/product:7", success=False)["blocked"]])
        self.repo("api")
        self.repo("api.web")
        self.git("api", "remote", "add", "origin", "git@github.com:acme/api.git")
        self.git("api.web", "remote", "add", "origin", "git@github.com:acme/api.web.git")
        self.call("init", "--language", "en")
        ok = self.lint("Closes acme/api.web#3 and edits ../api.web/client.py. Clone acme/api.web.git", repo="api.web")
        self.assertEqual(ok["status"], "ok")
        self.call("feature", "set-issue", "--slug", "book", "--task", "B1", "--issue", API_KEY, "--issue-id", "ENG-41")
        for text in ("Fixes ENG-41.x", "Calls acme/api#3.", "Edit ../api/x", "https://github.com/acme/api.git"):
            self.lint(text, repo="api.web", success=False)

    def test_a_recorded_outcome_opens_the_gate_without_run_state(self):
        self.feature()
        outcome = self.root.parent / "outcome.json"
        outcome.write_text(json.dumps({"sha": "abc", "pr": "u"}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome))
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "create-ticket")

    def test_lint_matches_whole_tokens_so_prefix_named_repos_pass(self):
        self.repo("api")
        self.repo("api-web")
        self.git("api", "remote", "add", "origin", "git@github.com:acme/api.git")
        self.git("api-web", "remote", "add", "origin", "git@github.com:acme/api-web.git")
        self.call("init", "--language", "en")
        ok = self.lint("Closes acme/api-web#3 and edits ../api-web/x\nUses the api-web client.", repo="api-web")
        self.assertEqual((ok["status"], ok["warnings"]), ("ok", []))
        self.lint("Calls acme/api#3 and ../api/x", repo="api-web", success=False)

    def test_lint_plan_file_blocks_keys_before_the_feature_exists(self):
        self.init()
        plan = self.root.parent / "plan.json"
        plan.write_text(json.dumps({"source": {"issue": "linear:acme:PARENT-1"}, "tasks": [
            {"id": "B1", "repo": "backend", "issue": "linear:acme:uuid-1", "issue_id": "ENG-41"}]}))
        draft = self.root.parent / "d.md"
        draft.write_text("Needs ENG-41 and PARENT-1\n")
        found = self.call("lint", "--repo", "frontend", "--file", str(draft), "--plan-file", str(plan), success=False)
        self.assertIn("ENG-41", [b["match"] for b in found["blocked"]])
        draft.write_text("Needs ENG-410\n")
        self.call("lint", "--repo", "frontend", "--file", str(draft), "--plan-file", str(plan))

    def test_set_issue_needs_the_canonical_key_and_values_are_required(self):
        self.feature()
        base = ("feature", "set-issue", "--slug", "book", "--task", "F1")
        self.call(*base, "--issue", "ENG-41", success=False)
        self.call(*base, success=False)
        self.call("feature", "set-draft", "--slug", "book", "--task", "F1", success=False)
        self.call("feature", "create", "--slug", "x", success=False)
        self.call(*base, "--issue", "linear:acme:uuid", "--issue-id", "ENG-41")

    def test_slug_flag_wins_over_the_file_and_qa_passed_opens_done(self):
        path = self.root.parent / "f.json"
        path.write_text(json.dumps({"slug": "other", "tasks": [{"id": "B1", "repo": "backend"},
            {"id": "F1", "repo": "frontend", "depends_on": ["B1"], "gate": "done"}]}))
        self.init()
        self.call("feature", "create", "--slug", "book", "--file", str(path))
        self.assertTrue((self.root / ".shipit-workspace/features/book.json").exists())
        outcome = self.root.parent / "o.json"
        outcome.write_text(json.dumps({"sha": "a", "pr": "u"}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome))
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "wait")
        outcome.write_text(json.dumps({"sha": "a", "pr": "u", "qa_passed": True}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome))
        self.assertEqual(self.call("next", "--feature", "book")["tasks"][1]["action"], "create-ticket")

    def test_lint_blocks_urls_that_end_in_a_sibling_term(self):
        self.feature()
        self.call("feature", "set-issue", "--slug", "book", "--task", "B1", "--issue", API_KEY, "--issue-id", "ENG-41")
        for text in ("https://github.com/acme/api-server/issues/3", "https://github.com/acme/api-server",
                     "https://linear.app/acme/issue/ENG-41/foo", "https://github.com/acme/api/issues/41"):
            self.lint(text, success=False)

    def test_lint_blocks_the_bare_linear_id_as_a_whole_token(self):
        self.feature()
        self.call("feature", "set-issue", "--slug", "book", "--task", "B1", "--issue", "linear:acme:uuid-7")
        self.lint("Follows uuid-7 closely", success=False)
        self.assertEqual(self.lint("Mentions uuid-70 only")["status"], "ok")

    def test_feature_create_and_flags_reject_bad_input(self):
        self.init()
        path = self.root.parent / "k.json"
        path.write_text(json.dumps({"tasks": [{"id": "A", "repo": "backend", "issue": "ENG-41"}]}))
        self.call("feature", "create", "--slug", "k", "--file", str(path), success=False)
        path.write_text(json.dumps({"tasks": [{"id": "A", "repo": "backend", "issue": "github-issues:"}]}))
        self.call("feature", "create", "--slug", "k", "--file", str(path), success=False)
        self.call("init", "--language", "plan=es,task", success=False)
        self.call("init", "--language", "plan=es,foo=en", success=False)
        self.call("init", "--language", "plan=es,task=en,plan=fr", success=False)
        self.call("init", "--language", "plan=es,pr=en,code=en", success=False)  # the hub passes only plan/task
        self.feature()
        outcome = self.root.parent / "o.json"
        outcome.write_text(json.dumps({"sha": "a", "pr": "u", "qa_passed": "no"}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome), success=False)

    def test_feature_rejects_mistyped_source_and_issue_id(self):
        self.init()
        path = self.root.parent / "t.json"
        for bad in ({"source": "x", "tasks": [{"id": "A", "repo": "backend"}]},
                    {"source": {"issue_id": 7}, "tasks": [{"id": "A", "repo": "backend"}]},
                    {"tasks": [{"id": "A", "repo": "backend", "issue_id": 5}]}):
            path.write_text(json.dumps(bad))
            self.call("feature", "create", "--slug", "t", "--file", str(path), success=False)

    def test_next_blocks_only_the_row_whose_repo_left_the_manifest(self):
        self.feature()
        manifest = self.root / ".shipit-workspace/workspace.json"
        data = json.loads(manifest.read_text())
        data["repos"] = [r for r in data["repos"] if r["name"] != "frontend"]
        manifest.write_text(json.dumps(data))
        rows = {r["id"]: r["action"] for r in self.call("next", "--feature", "book")["tasks"]}
        self.assertEqual(rows, {"B1": "run", "F1": "blocked"})

    def test_feature_rejects_malformed_tasks_as_blocked(self):
        self.init()
        path = self.root.parent / "m.json"
        path.write_text(json.dumps({"tasks": ["x"]}))
        self.call("feature", "create", "--slug", "m", "--file", str(path), success=False)

    def test_feature_rejects_cycles_unknown_repos_and_overwrites(self):
        self.feature()
        path = self.root.parent / "bad.json"
        for tasks in ([{"id": "A", "repo": "backend", "depends_on": ["B"]}, {"id": "B", "repo": "infra", "depends_on": ["A"]}],
                      [{"id": "A", "repo": "nowhere"}]):
            path.write_text(json.dumps({"tasks": tasks}))
            self.call("feature", "create", "--slug", "bad", "--file", str(path), success=False)
        self.call("feature", "create", "--slug", "book", "--file", str(path), success=False)

    def test_outcome_is_stored_atomically_and_leaves_no_temp_files(self):
        self.feature()
        outcome = self.root.parent / "outcome.json"
        outcome.write_text(json.dumps({"sha": "abc", "pr": "u", "provides": ["POST /bookings"]}))
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome))
        saved = json.loads((self.root / ".shipit-workspace/features/book.json").read_text())
        self.assertEqual(saved["tasks"][0]["outcome"]["provides"], ["POST /bookings"])
        self.assertEqual(saved["tasks"][0]["outcome"]["evidence"], [])
        self.assertEqual([p.name for p in (self.root / ".shipit-workspace/features").iterdir()], ["book.json"])
        outcome.write_text("{}")
        self.call("feature", "set-outcome", "--slug", "book", "--task", "B1", "--outcome-file", str(outcome), success=False)

    def test_lint_blocks_paths_slugs_keys_and_the_parent_ticket(self):
        self.feature()
        for text, rule in (("Read ../backend/openapi.yaml", "sibling path"),
                           (f"See {self.root / 'backend'}", "sibling path"),
                           ("Calls acme/api-server", "sibling origin"),
                           ("Blocked by github-issues:acme/api:41", "issue key"),
                           ("Blocked by acme/api#41", "issue key"),
                           (f"Part of {PARENT_KEY}", "issue key"),
                           (f"Part of {self.root}", "parent path")):
            found = self.lint(text, success=False)
            self.assertIn(rule, [b["rule"] for b in found["blocked"]], text)

    def test_lint_warns_only_on_a_bare_sibling_name_and_allows_own_key(self):
        self.feature()
        found = self.lint("Show a backend error to the user.\nCloses github-issues:acme/web:3\n")
        self.assertEqual(found["status"], "ok")
        self.assertEqual([w["match"] for w in found["warnings"]], ["backend"])
        self.assertEqual(self.lint("Reads API_BASE_URL.", repo="backend")["warnings"], [])


if __name__ == "__main__":
    unittest.main()
