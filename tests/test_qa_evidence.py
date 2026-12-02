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
        for name in ("AC1.webm", "AC2.webm", "AC2.png", "AC1-trace.zip"):
            (self.folder / name).write_bytes(b"x")
        (self.folder / "pr-comment.md").write_text(
            "## QA evidence\n\n### AC1 — Orders\n\n![AC1](./AC1.webm)\n\n"
            "### AC2 — Export\n\n![AC2](./AC2.webm)\n\n![AC2 failure](./AC2.png)\n")

    def post(self, success=True):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.folder), PR],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def gh(self):
        return json.loads(self.store.read_text())

    def test_attaches_exactly_the_referenced_files_and_posts_once(self):
        result = self.post()
        self.assertEqual(result["status"], "posted")
        self.assertEqual(result["attached"], ["AC1.webm", "AC2.webm", "AC2.png"])
        comment = [call for call in self.gh()["calls"] if call["args"][:2] == ["pr", "comment"]
                   and "--help" not in call["args"]]
        self.assertEqual(len(comment), 1)
        self.assertEqual(Path(comment[0]["cwd"]).resolve(), self.folder.resolve())
        attached = [a for i, a in enumerate(comment[0]["args"]) if comment[0]["args"][i - 1] == "--attach"]
        self.assertEqual(attached, ["./AC1.webm", "./AC2.webm", "./AC2.png"])
        body = self.gh()["comments"][0]["body"]
        self.assertTrue(body.startswith("<!-- shipit-qa ENG-412 20261202-150000 -->"))
        self.assertNotIn("](./", body)
        self.assertEqual(self.post()["status"], "exists")
        self.assertEqual(len(self.gh()["comments"]), 1)

    def test_missing_evidence_or_closed_pr_posts_nothing(self):
        (self.folder / "AC2.png").unlink()
        self.assertIn("AC2.png", self.post(success=False)["reason"])
        (self.folder / "AC2.png").write_bytes(b"x")
        data = self.gh()
        data["state"] = "MERGED"
        self.store.write_text(json.dumps(data))
        self.assertIn("not open", self.post(success=False)["reason"])
        self.assertEqual(self.gh()["comments"], [])

    def test_upload_that_leaves_a_local_reference_is_reported(self):
        gh = self.directory / "bin/gh"
        gh.write_text(gh.read_text().replace('body = body.replace', 'body = body if "AC2.png" in name else body.replace'))
        self.assertIn("AC2.png", self.post(success=False)["reason"])


if __name__ == "__main__":
    unittest.main()
