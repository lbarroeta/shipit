#!/usr/bin/env python3
"""Post a qa attempt's videos on its PR, once, whatever each criterion's outcome. No results table.

    python3 post_evidence.py <attempt folder> <PR url>

Builds pr-comment.md from the folder's results.json: every criterion, a criterion that is not
`pass` with its outcome. Prints JSON: {"status": "posted"|"exists", "url": ..., "attached": [...]},
{"status": "skipped", "reason": ...} when no criterion has a video, or
{"status": "blocked", "reason": ...} with exit code 1.
Standard library only; no shell.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

REFERENCE = re.compile(r"\]\(\./([^)\s]+)\)")  # ![AC1](./AC1.webm): gh rewrites it to the uploaded asset
LIMIT = 50  # gh pr comment --attach maximum per command


class Blocked(Exception):
    pass


def gh(*args, cwd=None):
    result = subprocess.run(["gh", *args], capture_output=True, text=True, cwd=cwd)
    if result.returncode:
        raise Blocked(f"gh {' '.join(args[:2])}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def find(pr, marker):
    comments = json.loads(gh("pr", "view", pr, "--json", "comments"))["comments"]
    return next((comment for comment in comments if marker in comment["body"]), None)


def section(entry):
    """### <AC> — <criterion>, a pending outcome (and its reason) when not `pass`, then the video if any."""
    # MANUAL entries carry no criterion text: the heading is then the AC alone.
    parts = [f"### {entry['ac']}" + (f" — {entry['criterion']}" if entry.get("criterion") else "")]
    if entry.get("outcome") != "pass":
        parts.append(f"Outcome: **{entry.get('outcome')}**" + (f" — {entry['reason']}" if entry.get("reason") else ""))
    if entry.get("video"):
        parts.append(f"![{entry['ac']}](./{entry['video']})")
    return "\n\n".join(parts)


def post(folder, pr):
    if not re.match(r"https://[^/]+/[^/]+/[^/]+/pull/\d+$", pr):
        raise Blocked(f"PR url required (https://<host>/<owner>/<repo>/pull/<n>), got {pr!r}.")
    results = json.loads((folder / "results.json").read_text())
    missing = [entry.get("ac") for entry in results if (entry.get("video") or entry.get("outcome") == "pass")
               and not (folder / (entry.get("video") or "")).is_file()]
    if missing:
        raise Blocked(f"Criteria without their video in {folder}: {', '.join(map(str, missing))}.")
    files = [entry["video"] for entry in results if entry.get("video")]
    if not files:
        return {"status": "skipped", "reason": "No criterion has a video; nothing posted."}
    # Folder is <git common dir>/shipit/qa/<issue-id>/<attempt>: one comment per attempt.
    marker = f"<!-- shipit-qa {folder.parent.name} {folder.name} -->"
    body_file = folder / "pr-comment.md"
    body_file.write_text("\n\n".join(
        [f"{marker}\n## QA — {folder.parent.name}"] + [section(entry) for entry in results]) + "\n")
    if len(files) > LIMIT:
        raise Blocked(f"{len(files)} files referenced; gh attaches at most {LIMIT} per comment.")
    if "--attach" not in gh("pr", "comment", "--help"):
        raise Blocked("This gh cannot attach files to a comment; update gh (`gh pr comment --help` must list --attach).")
    existing = find(pr, marker)
    if existing:
        return {"status": "exists", "url": existing["url"], "attached": files}
    if json.loads(gh("pr", "view", pr, "--json", "state"))["state"] != "OPEN":
        raise Blocked(f"{pr} is not open; evidence stays in {folder}.")
    # Run from the folder so each --attach path is spelled exactly as the body references it.
    gh("pr", "comment", pr, "--body-file", body_file.name,
       *[part for name in files for part in ("--attach", f"./{name}")], cwd=folder)
    posted = find(pr, marker)
    if not posted:
        raise Blocked(f"Posted, but no comment on {pr} carries {marker}; check the PR by hand.")
    left = REFERENCE.findall(posted["body"])
    if left:
        raise Blocked(f"{posted['url']} still points at local files {', '.join(left)}: they were not uploaded.")
    return {"status": "posted", "url": posted["url"], "attached": files}


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise Blocked(__doc__.strip().splitlines()[2].strip())
        print(json.dumps(post(Path(sys.argv[1]).resolve(), sys.argv[2])))
    except (Blocked, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}))
        sys.exit(1)
