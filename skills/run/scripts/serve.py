#!/usr/bin/env python3
"""Serve the app from one checkout for run's automatic QA, on a free port; stop it afterwards.

    python3 serve.py --repo <checkout> start
    python3 serve.py --repo <checkout> stop

`qa.serve` in .shipit/config.json is the repo's own foreground command, run through the
shell like every configured command; `{port}` in it and in `qa.url` becomes a free port,
also exported as PORT. Prints JSON; a failure prints {"status": "blocked", "reason": ...}
and exits 1.
"""
import argparse
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

READY_SECONDS = 180  # a cold Rails or bundler boot


class Blocked(Exception):
    pass


def files(repo):
    common = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True)
    if common.returncode:
        raise Blocked(f"{repo} is not a git checkout.")
    # One server per checkout, so card worktrees serve side by side.
    key = hashlib.sha256(str(repo).encode()).hexdigest()[:16]
    base = Path(common.stdout.strip()) / "shipit/serve"
    return base / f"{key}.json", base / f"{key}.log"


def settings(repo):
    qa = json.loads((repo / ".shipit/config.json").read_text()).get("qa") or {}
    serve, url = qa.get("serve"), qa.get("url")
    if not isinstance(serve, str) or not serve.strip():
        raise Blocked("qa.serve is not set in .shipit/config.json; there is no command to serve the app.")
    if not isinstance(url, str) or not url.startswith(("http://localhost", "http://127.0.0.1")):
        raise Blocked("qa.url must be a local http URL, e.g. http://localhost:{port}.")
    return serve, url


def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop(repo):
    record, _ = files(repo)
    if not record.exists():
        return {"status": "stopped", "pid": None}
    pid = json.loads(record.read_text())["pid"]
    # start_new_session made the server its own process group: stop it with every child it spawned.
    # shortcut: a pid recorded by a crash long ago could be reused; record the start time if that shows up.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if group_alive(pid):
            os.killpg(pid, sig)
            for _ in range(50):
                if not group_alive(pid):
                    break
                time.sleep(0.2)
    record.unlink()
    return {"status": "stopped", "pid": pid}


def tail(log):
    return "\n".join(log.read_text(errors="replace").splitlines()[-20:]) if log.exists() else ""


def start(repo):
    serve, url = settings(repo)
    stop(repo)  # a server a crashed run left behind
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = str(probe.getsockname()[1])
    command, url = serve.replace("{port}", port), url.replace("{port}", port)
    record, log = files(repo)
    record.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as out:
        process = subprocess.Popen(command, shell=True, cwd=repo, stdin=subprocess.DEVNULL, stdout=out,
                                   stderr=subprocess.STDOUT, start_new_session=True,
                                   env={**os.environ, "PORT": port})
    record.write_text(json.dumps({"pid": process.pid, "url": url, "command": command}))
    deadline = time.monotonic() + READY_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stop(repo)
            raise Blocked(f"qa.serve exited with {process.returncode} before {url} answered. "
                          f"Log {log}:\n{tail(log)}")
        try:
            urllib.request.urlopen(url, timeout=2)
        except urllib.error.HTTPError:
            pass  # any HTTP answer means it is up; QA judges the page
        except OSError:
            time.sleep(1)
            continue
        return {"status": "serving", "url": url, "pid": process.pid, "log": str(log)}
    stop(repo)
    raise Blocked(f"{url} did not answer within {READY_SECONDS}s. Log {log}:\n{tail(log)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("command", choices=["start", "stop"])
    args = parser.parse_args()
    try:
        repo = Path(args.repo).resolve()
        print(json.dumps(start(repo) if args.command == "start" else stop(repo)))
    except (Blocked, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}))
        sys.exit(1)
