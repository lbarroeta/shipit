import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/qa/scripts/post_evidence.py"
PR = "https://github.com/acme/app/pull/7"
# Stands in for gh: keeps the PR's comments in a JSON file, uploads a referenced ./file by rewriting it.
FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
store = Path(os.environ["FAKE_GH_STORE"])
data = json.loads(store.read_text())
args = sys.argv[1:]
data["calls"].append({"args": args, "cwd": os.getcwd()})
if args[:3] == ["pr", "comment", "--help"]:
    print("--attach file  Attach an image or video file")
elif args[:2] == ["pr", "view"]:
    field = args[args.index("--json") + 1]
    print(json.dumps({"comments": data["comments"]} if field == "comments" else {"state": data["state"]}))
elif args[:2] == ["pr", "comment"]:
    body = Path(args[args.index("--body-file") + 1]).read_text()
    for name in [args[i + 1] for i, a in enumerate(args) if a == "--attach"]:
        body = body.replace(f"]({name})", f"](https://github.com/user-attachments/assets/{name[2:]})")
    data["comments"].append({"body": body, "url": f"{args[2]}#issuecomment-{len(data['comments']) + 1}"})
store.write_text(json.dumps(data))
'''


class PostEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp())
        bin_dir = self.directory / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_GH)
        (bin_dir / "gh").chmod(0o755)
        self.store = self.directory / "gh.json"
        self.store.write_text(json.dumps({"comments": [], "calls": [], "state": "OPEN"}))
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                    "FAKE_GH_STORE": str(self.store)}
        self.folder = self.directory / "shipit/qa/ENG-412/20261202-150000"
        self.folder.mkdir(parents=True)
        for name in ("AC1.webm", "AC2.webm", "AC2.png", "AC3.webm"):
            (self.folder / name).write_bytes(b"x")
        self.write_results([
            {"ac": "AC1", "criterion": "Orders list shows its heading", "outcome": "pass", "video": "AC1.webm"},
            {"ac": "AC3", "criterion": "Totals add up", "outcome": "pass", "video": "AC3.webm"}])

    def write_results(self, results):
        (self.folder / "results.json").write_text(json.dumps(results))

    def post(self, success=True):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.folder), PR],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def gh(self):
        return json.loads(self.store.read_text())

    def test_posts_every_video_without_results_and_only_once(self):
        result = self.post()
        self.assertEqual(result["status"], "posted")
        self.assertEqual(result["attached"], ["AC1.webm", "AC3.webm"])
        comment = [call for call in self.gh()["calls"] if call["args"][:2] == ["pr", "comment"]
                   and "--help" not in call["args"]]
        self.assertEqual(len(comment), 1)
        self.assertEqual(Path(comment[0]["cwd"]).resolve(), self.folder.resolve())
        attached = [a for i, a in enumerate(comment[0]["args"]) if comment[0]["args"][i - 1] == "--attach"]
        self.assertEqual(attached, ["./AC1.webm", "./AC3.webm"])
        body = self.gh()["comments"][0]["body"]
        self.assertTrue(body.startswith("<!-- shipit-qa ENG-412 20261202-150000 -->"))
        self.assertIn("### AC1 — Orders list shows its heading", body)
        self.assertNotIn("|", body)  # no results table
        self.assertNotIn("](./", body)
        self.assertEqual(self.post()["status"], "exists")
        self.assertEqual(len(self.gh()["comments"]), 1)

    def test_criteria_not_passed_are_posted_with_their_outcome(self):
        self.write_results([
            {"ac": "AC1", "criterion": "Orders list shows its heading", "outcome": "pass", "video": "AC1.webm"},
            {"ac": "AC2", "criterion": "Export downloads", "outcome": "unclear", "video": "AC2.webm",
             "reason": "file name not visible"},
            {"ac": "AC4", "criterion": "Design contract has D24", "outcome": "manual", "reason": "a doc check"}])
        result = self.post()
        self.assertEqual(result["status"], "posted")
        self.assertEqual(result["attached"], ["AC1.webm", "AC2.webm"])
        body = self.gh()["comments"][0]["body"]
        self.assertIn("### AC2 — Export downloads\n\nOutcome: **unclear** — file name not visible\n\n![AC2]", body)
        self.assertIn("### AC4 — Design contract has D24\n\nOutcome: **manual** — a doc check", body)
        self.assertNotIn("Outcome: **pass**", body)

    def test_no_video_missing_video_or_closed_pr_posts_nothing(self):
        self.write_results([{"ac": "AC4", "outcome": "manual", "reason": "needs a real email inbox"}])
        self.assertEqual(self.post()["status"], "skipped")
        self.write_results([])
        self.assertEqual(self.post()["status"], "skipped")
        self.write_results([{"ac": "AC1", "outcome": "pass", "video": "AC9.webm"}])
        self.assertIn("AC1", self.post(success=False)["reason"])
        self.write_results([{"ac": "AC1", "outcome": "pass", "video": "AC1.webm"}])
        data = self.gh()
        data["state"] = "MERGED"
        self.store.write_text(json.dumps(data))
        self.assertIn("not open", self.post(success=False)["reason"])
        self.assertEqual(self.gh()["comments"], [])

    def test_upload_that_leaves_a_local_reference_is_reported(self):
        gh = self.directory / "bin/gh"
        gh.write_text(gh.read_text().replace('body = body.replace', 'body = body if "AC3" in name else body.replace'))
        self.assertIn("AC3.webm", self.post(success=False)["reason"])


if __name__ == "__main__":
    unittest.main()
