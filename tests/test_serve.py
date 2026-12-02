import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/run/scripts/serve.py"


class ServeTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp()).resolve()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / ".shipit").mkdir()
        self.configure(f"{shlex.quote(sys.executable)} -m http.server {{port}} --bind 127.0.0.1")
        (self.repo / "index.html").write_text("<h1>Orders</h1>")
        self.addCleanup(self.call, "stop")

    def configure(self, serve):
        (self.repo / ".shipit/config.json").write_text(
            json.dumps({"qa": {"serve": serve, "url": "http://127.0.0.1:{port}"}}))

    def call(self, command, success=True):
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), command],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def answers(self, url):
        try:
            return b"Orders" in urllib.request.urlopen(url, timeout=2).read()
        except OSError:
            return False

    def test_serves_this_checkout_on_a_free_port_and_stops_it(self):
        first = self.call("start")
        self.assertEqual(first["status"], "serving")
        self.assertTrue(self.answers(first["url"]))
        # A second start replaces the server a crashed run would have left behind.
        second = self.call("start")
        with self.assertRaises(ProcessLookupError):
            os.killpg(first["pid"], 0)
        self.assertTrue(self.answers(second["url"]))
        self.assertEqual(self.call("stop")["pid"], second["pid"])
        self.assertFalse(self.answers(second["url"]))
        self.assertIsNone(self.call("stop")["pid"])

    def test_command_that_exits_or_missing_config_blocks_with_the_reason(self):
        self.configure("echo boot failed; exit 3")
        reason = self.call("start", success=False)["reason"]
        self.assertIn("exited with 3", reason)
        self.assertIn("boot failed", reason)
        self.configure("")
        self.assertIn("qa.serve is not set", self.call("start", success=False)["reason"])


if __name__ == "__main__":
    unittest.main()
