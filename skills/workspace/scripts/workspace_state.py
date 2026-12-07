#!/usr/bin/env python3
"""Workspace manifest, feature state, gates and isolation lint for shipit:workspace. Stdlib only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid


class Blocked(Exception):
    pass


STATE = ".shipit-workspace"
# Stage order of a run (run_state.py); a gate is met once the upstream run reached it.
STAGES = ["preparing", "sync_before", "plan", "implement", "review", "qa_check", "sync_after", "handoff", "qa", "done"]
GATES = ("qa", "done")
ADAPTERS = ("github-issues", "linear", "jira", "shortcut")


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if result.returncode:
        raise Blocked(f"git {' '.join(args)}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.rstrip("\n")


def git_ok(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def is_repo(path):
    return git_ok(path, "rev-parse", "--is-inside-work-tree") == "true"


def read_json(path):
    try:
        value = json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise Blocked(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Blocked(f"JSON object required in {path}.")
    return value


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def children(root):
    """Immediate child git repos. Skips worktrees/, hidden folders and linked worktrees."""
    found = []
    for path in sorted(Path(root).iterdir()):
        if not path.is_dir() or path.name.startswith(".") or path.name == "worktrees":
            continue
        # Linked worktree: its git dir differs from the common one. Not a repo of its own.
        if git_ok(path, "rev-parse", "--show-toplevel") != str(path.resolve()):
            continue
        if git_ok(path, "rev-parse", "--git-dir") != git_ok(path, "rev-parse", "--git-common-dir"):
            continue
        found.append({"name": path.name, "path": path.name})
    return found


def detect(root):
    root = Path(root).resolve()
    if is_repo(root):
        return {"workspace": False, "reason": "root is a git repo", "repos": []}
    repos = children(root)
    return {"workspace": len(repos) >= 2, "initialized": (root / STATE / "workspace.json").exists(),
            "reason": None if len(repos) >= 2 else f"{len(repos)} child git repos; at least 2 needed", "repos": repos}


def manifest(root):
    return read_json(Path(root) / STATE / "workspace.json")


def repo_path(root, name):
    entry = next((r for r in manifest(root)["repos"] if r["name"] == name), None)
    if not entry:
        raise Blocked(f"Repo {name} is not in the workspace manifest.")
    return (Path(root) / entry["path"]).resolve()


def parse_map(items):
    out = {}
    for item in items or []:
        name, _, values = item.partition("=")
        out[name] = [v for v in values.split(",") if v]
    return out


def parse_language(value):
    if not value:
        return None
    if "=" not in value:
        return {"plan": value, "task": value}
    parts = [p.partition("=")[::2] for p in value.split(",")]
    pairs = dict(parts)
    if len(parts) != len(pairs) or set(pairs) != {"plan", "task"} or not all(pairs.values()):
        raise Blocked("--language is a tag (`es`) or exactly `plan=es,task=en`.")
    return pairs


def init(root, args):
    root = Path(root).resolve()
    found = detect(root)
    if not found["workspace"]:
        raise Blocked(found["reason"])
    old = manifest(root) if (root / STATE / "workspace.json").exists() else {}
    old_repos = {r["name"]: r for r in old.get("repos", [])}
    contracts, consumes = parse_map(args.contracts), parse_map(args.consumes)
    report, repos = [], []
    for repo in found["repos"]:
        config = root / repo["path"] / ".shipit/config.json"
        try:
            read_json(config)
        except Blocked as exc:
            report.append({"name": repo["name"], "ok": False, "reason": str(exc)})
            continue
        report.append({"name": repo["name"], "ok": True})
        entry = {**old_repos.get(repo["name"], {}), **repo}
        for key, given in (("contracts", contracts), ("consumes", consumes)):
            if repo["name"] in given:
                entry[key] = given[repo["name"]]
        repos.append(entry)
    kept = {r["name"] for r in repos}
    for entry in repos:
        if "consumes" in entry:
            entry["consumes"] = [n for n in entry["consumes"] if n in kept]
    if len(repos) < 2:
        return {"status": "blocked", "reason": "Fewer than 2 repos have a valid .shipit/config.json.", "repos": report}
    language = parse_language(args.language) or old.get("language") or {"plan": "en", "task": "en"}
    write_json(root / STATE / "workspace.json",
               {"version": 1, "name": old.get("name", root.name), "language": language, "repos": repos})
    return {"status": "written", "path": str(root / STATE / "workspace.json"), "repos": report}


def feature_path(root, slug):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise Blocked("Feature slug must be lowercase letters, digits and hyphens.")
    return Path(root) / STATE / "features" / f"{slug}.json"


def require_key(issue):
    # The key `run` saves (orchestration.md § Task snapshot); anything else never matches a run's state.
    if not isinstance(issue, str) or not re.fullmatch(rf"(?:{'|'.join(ADAPTERS)}):.+:.+", issue):
        raise Blocked(f"Issue must be the canonical key `<adapter>:<workspace>:<id>`, adapter one of {ADAPTERS}: {issue!r}.")


def check_outcome(outcome):
    if not isinstance(outcome, dict):
        raise Blocked("Outcome must be an object.")
    for key in ("sha", "pr"):
        if not isinstance(outcome.get(key), str) or not outcome[key]:
            raise Blocked(f"Outcome needs a non-empty {key}.")
    if "qa_passed" in outcome and not isinstance(outcome["qa_passed"], bool):
        raise Blocked("Outcome qa_passed must be true or false.")
    # The run's `validated_tree` when it delivered; `next` asks for a new outcome once the run moves past it.
    if "revision" in outcome and (not isinstance(outcome["revision"], str) or not outcome["revision"]):
        raise Blocked("Outcome revision must be a non-empty string.")


def validate_feature(root, feature):
    source = feature.get("source", {})
    texts = [source.get("issue"), source.get("issue_id")] if isinstance(source, dict) else []
    texts += [t.get("issue_id") for t in feature.get("tasks") or [] if isinstance(t, dict)]
    # Hub-only record for just-in-time tickets: the confirmed need and each task's own scope.
    texts += [feature.get("need")] + [t.get("requirement") for t in feature.get("tasks") or [] if isinstance(t, dict)]
    if not isinstance(source, dict) or any(v is not None and (not isinstance(v, str) or not v) for v in texts):
        raise Blocked("source must be an object; issue, issue_id, need and requirement values must be non-empty strings.")
    mode = source.get("mode")
    stored = [("need", feature.get("need"))] + [(f"task {t.get('id')} requirement", t.get("requirement"))
                                               for t in feature.get("tasks") or [] if isinstance(t, dict)]
    required = [k for k, v in stored if not v and (k == "need" and mode == "need" or k != "need" and mode in ("need", "split"))]
    # A `<...>` value is the untouched feature.json template.
    placeholders = [k for k, v in stored if isinstance(v, str) and v.startswith("<")]
    if required or placeholders:
        raise Blocked(f"Mode {mode} needs real text for {required}; replace template placeholders {placeholders}.")
    names = {r["name"] for r in manifest(root)["repos"]}
    tasks = feature.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise Blocked("Feature needs a non-empty tasks list.")
    if not all(isinstance(t, dict) and isinstance(t.get("depends_on", []), list) for t in tasks):
        raise Blocked("Each task must be an object and depends_on a list.")
    ids = [t.get("id") for t in tasks]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise Blocked("Task ids must be unique, non-empty strings.")
    for task in tasks:
        if task.get("outcome") is not None:
            check_outcome(task["outcome"])
        if task.get("issue") is not None:
            require_key(task["issue"])
        if task.get("repo") not in names:
            raise Blocked(f"Task {task['id']}: repo {task.get('repo')} is not in the manifest.")
        if task.get("gate", "qa") not in GATES:
            raise Blocked(f"Task {task['id']}: gate must be one of {GATES}.")
        if set(task.get("depends_on", [])) - set(ids):
            raise Blocked(f"Task {task['id']}: depends_on names an unknown task.")
    # Kahn's walk: a cycle leaves tasks that never become ready.
    done, left = set(), {t["id"]: set(t.get("depends_on", [])) for t in tasks}
    while left:
        ready = [i for i, d in left.items() if d <= done]
        if not ready:
            raise Blocked(f"Dependency cycle among {sorted(left)}.")
        done |= set(ready)
        left = {i: d for i, d in left.items() if i not in done}


def feature(root, args):
    path = feature_path(root, args.slug)
    needs = {"create": "file", "set-issue": "issue", "set-draft": "draft", "set-outcome": "outcome_file"}[args.action]
    if not getattr(args, needs):
        raise Blocked(f"{args.action} needs --{needs.replace('_', '-')}.")
    if args.action == "create":
        if path.exists():
            raise Blocked(f"Feature {args.slug} already exists.")
        value = {**read_json(args.file), "slug": args.slug}
        if not all(isinstance(t, dict) for t in value.get("tasks") or []):
            raise Blocked("Each task must be an object.")
        for task in value.get("tasks", []):
            task.setdefault("depends_on", [])
            task.setdefault("gate", "qa")
            task.setdefault("issue", None)
            task.setdefault("draft", None)
            task.setdefault("outcome", None)
        validate_feature(root, value)
        write_json(path, value)
        return {"status": "created", "path": str(path)}
    value = read_json(path)
    task = next((t for t in value["tasks"] if t["id"] == args.task), None)
    if not task:
        raise Blocked(f"Task {args.task} is not in feature {args.slug}.")
    if args.action == "set-issue":
        require_key(args.issue)
        task["issue"] = args.issue
        if args.issue_id:
            task["issue_id"] = args.issue_id
    elif args.action == "set-draft":
        task["draft"] = args.draft
    else:
        outcome = read_json(args.outcome_file)
        check_outcome(outcome)
        task["outcome"] = {"provides": [], "env": [], "evidence": [], **outcome}
    write_json(path, value)
    return {"status": "updated", "task": task}


def run_state(repo, issue):
    """The run's state.json for `issue` in `repo` (the repo's shared run state); {} if no run."""
    common = git_ok(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not issue or not common:
        return {}
    state = Path(common) / "shipit/runs" / hashlib.sha256(json.dumps(issue, sort_keys=True).encode()).hexdigest() / "state.json"
    try:
        return json.loads(state.read_text())
    except (OSError, ValueError):
        return {}


def reached(stage, gate):
    return stage in STAGES and STAGES.index(stage) >= STAGES.index(gate)


def next_actions(root, slug):
    value = read_json(feature_path(root, slug))
    tasks = {t["id"]: t for t in value["tasks"]}
    for t in tasks.values():
        try:
            path = repo_path(root, t["repo"])
        except Blocked:
            t["stage"], t["fresh"] = "?", False  # repo left the manifest: this row is blocked, the others still read
            continue
        # No run state (manual mode): a recorded outcome means its PR is open (qa gate), or human QA passed (`qa_passed: true`, done gate).
        run = run_state(path, t.get("issue"))
        t["stage"] = run.get("stage") or (
            None if not t.get("outcome") else "done" if t["outcome"].get("qa_passed") is True else "qa")
        # An outcome of an older delivery (QA repair, replan) is as good as none. Manual mode has no run revision.
        revision = run.get("validated_tree")
        t["fresh"] = bool(t.get("outcome")) and (not revision or t["outcome"].get("revision") == revision)
    rows = []
    for t in tasks.values():
        # Downstream is written from the real outcome, so a dependency counts only once it is recorded.
        unmet = [d for d in t.get("depends_on", [])
                 if not (reached(tasks[d]["stage"], t.get("gate", "qa")) and tasks[d]["fresh"])]
        if t["stage"] == "?":
            action = "blocked"
        elif t["stage"] and reached(t["stage"], "qa"):
            # A run that reached qa without a recorded outcome (interrupted session) must be collected first.
            action = "delivered" if t["fresh"] else "collect-outcome"
        elif unmet:
            action = "wait"
        elif t.get("issue"):
            action = "run"
        else:
            action = "publish-ticket" if t.get("draft") else "create-ticket"
        rows.append({"id": t["id"], "repo": t["repo"], "issue": t.get("issue"), "stage": t["stage"],
                     "action": action, "unmet": unmet})
    return {"feature": slug, "tasks": rows}


def sibling_terms(root, repo, plan=None):
    """What a child's text must never name: sibling paths, origins, issue keys, the parent ticket."""
    entries = manifest(root)["repos"]
    block, warn, keys = [], [], []
    plans = [read_json(f) for f in sorted((Path(root) / STATE / "features").glob("*.json"))]
    for data in plans + ([plan] if plan else []):
        keys += [(data.get("source") or {}).get(k) for k in ("issue", "issue_id")]
        for t in data.get("tasks", []):
            if t.get("repo") != repo:
                keys += [t.get("issue"), t.get("issue_id")]
    for key in filter(None, keys):
        block.append(("issue key", key))
        if key.startswith("linear:"):
            block.append(("issue key", key.rsplit(":", 1)[-1]))  # the bare immutable id
        slug, _, number = key.split(":", 1)[-1].rpartition(":")
        if slug and number:
            block += [("issue key", f"{slug}#{number}"), ("issue key", f"{slug}/issues/{number}")]
            if "/" in slug:
                block.append(("issue key", f"{slug}:{number}"))  # adapter-free form
    block.append(("parent path", str(Path(root).resolve())))
    for entry in entries:
        if entry["name"] == repo:
            continue
        path = entry["path"]
        block += [("sibling path", f"../{path}"), ("sibling path", str((Path(root) / path).resolve()))]
        origin = git_ok(Path(root) / path, "config", "--get", "remote.origin.url") or ""
        match = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", origin)
        if match:
            block.append(("sibling origin", match[1]))
        warn.append(entry["name"])
    return block, warn


def names(term, line, dots=False):
    """`term` as a whole token: `acme/api` is not found in `acme/api-web`, `../api` not in `../api-client`; a URL ending in the term is found.
    `dots`: repo names and paths also continue over `.web` (not `.git`); issue keys never do, so `ENG-41.x` is found."""
    end = r"(?![\w-]|\.(?!git\b)\w)" if dots else r"(?![\w-])"
    return re.search(rf"(?<![\w.-]){re.escape(term)}{end}", line, re.I)


def lint(root, args):
    repo_path(root, args.repo)
    text = Path(args.file).read_text()
    block, warn = sibling_terms(root, args.repo, read_json(args.plan_file) if args.plan_file else None)
    blocked, warnings = [], []
    for number, line in enumerate(text.splitlines(), 1):
        for rule, term in block:
            if names(term, line, rule != "issue key" and rule != "parent path"):
                blocked.append({"rule": rule, "match": term, "line": number})
        for name in warn:
            if names(name, line, True):
                warnings.append({"rule": "bare sibling name", "match": name, "line": number})
    if blocked:
        return {"status": "blocked", "reason": "Draft names the other side of the workspace.",
                "blocked": blocked, "warnings": warnings}
    return {"status": "ok", "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("detect", "init", "feature", "next", "lint"):
        sub = commands.add_parser(name)
        sub.add_argument("--root", default=".")
        if name == "init":
            sub.add_argument("--language", help="`es` for plan and task, or `plan=es,task=en`")
            sub.add_argument("--contracts", action="append", help="`name=file,file`; repeatable")
            sub.add_argument("--consumes", action="append", help="`name=repo,repo`; repeatable")
        elif name == "feature":
            sub.add_argument("action", choices=["create", "set-issue", "set-draft", "set-outcome"])
            sub.add_argument("--slug", required=True)
            sub.add_argument("--file", help="create: JSON with source, contract and tasks")
            sub.add_argument("--task")
            sub.add_argument("--issue", help="canonical key, exactly as `run` saves it")
            sub.add_argument("--issue-id", help="the human-readable id, e.g. ENG-41, so lint can block it")
            sub.add_argument("--draft")
            sub.add_argument("--outcome-file")
        elif name == "next":
            sub.add_argument("--feature", required=True)
        elif name == "lint":
            sub.add_argument("--repo", required=True)
            sub.add_argument("--file", required=True)
            sub.add_argument("--plan-file", help="a feature JSON not yet created: its keys are blocked too")
    args = parser.parse_args()
    if args.command == "detect":
        output = detect(args.root)
    elif args.command == "init":
        output = init(args.root, args)
    elif args.command == "feature":
        output = feature(args.root, args)
    elif args.command == "next":
        output = next_actions(args.root, args.feature)
    else:
        output = lint(args.root, args)
    print(json.dumps(output, ensure_ascii=False))
    if output.get("status") == "blocked":
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (Blocked, OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        sys.exit(1)
