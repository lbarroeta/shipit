#!/usr/bin/env python3
"""Local Git preparation and durable checkpoints for shipit:run. No shell execution."""

import argparse
import contextlib
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid


class Blocked(Exception):
    pass


def git(repo, *args, env=None):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, env=env
    )
    if result.returncode:
        raise Blocked(f"git {' '.join(args)}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.rstrip("\n")


def git_ok(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True).returncode == 0


def git_dir(repo, flag):
    path = Path(git(repo, "rev-parse", flag))
    return (path if path.is_absolute() else repo / path).resolve()


def read_json(path):
    try:
        value = json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise Blocked(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Blocked(f"JSON object required in {path}.")
    return value


def read_result(path):
    result = read_json(path)
    for field in ("status", "artifact"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise Blocked(f"Subagent result needs a non-empty {field} string.")
    for field in ("requested", "effective"):
        if field in result:
            route = result[field]
            if not isinstance(route, dict):
                raise Blocked(f"Subagent {field} must be an object.")
            for key, value in route.items():
                if key not in {"model", "effort"} or (value is not None and (
                        not isinstance(value, str) or not value.strip())):
                    raise Blocked(f"Subagent {field} needs model/effort strings or null values.")
    if "validation" in result:
        checks = result["validation"]
        if not isinstance(checks, list) or any(
            not isinstance(check, dict) or not isinstance(check.get("command"), str)
            or not check["command"].strip() or type(check.get("exit_code")) is not int
            for check in checks
        ):
            raise Blocked("Subagent validation needs command strings and integer exit codes.")
    if "files" in result and (not isinstance(result["files"], list) or any(
            not isinstance(name, str) or not name for name in result["files"])):
        raise Blocked("Subagent files manifest must be a list of non-empty path strings.")
    if "delivery_status" in result and not isinstance(result["delivery_status"], str):
        raise Blocked("Subagent delivery_status must be a string.")
    return result


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def locations(repo, key):
    root = git_dir(repo, "--git-common-dir") / "shipit"
    run_dir = root / "runs" / digest(key)
    locks = [root / "locks" / f"issue-{digest(key)}.json",
             root / "locks" / f"checkout-{digest(str(repo))}.json"]
    return run_dir, locks


def acquire(locks, owner, repo):
    acquired = []
    try:
        for path in locks:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError as exc:
                raise Blocked(f"Run already active: {path}. Inspect it; never remove an active lock.") from exc
            acquired.append(path)
            with os.fdopen(fd, "w") as stream:
                # `repo` lets the metrics hook tell this checkout's lock from another worktree's.
                json.dump({"owner": owner, "repo": str(repo)}, stream)
    except BaseException:
        for path in acquired:
            path.unlink()
        raise


def require_owner(state, locks, owner):
    if state.get("owner") != owner or not all(
        path.exists() and read_json(path).get("owner") == owner for path in locks
    ):
        raise Blocked("This coordinator does not own both run locks.")


def release(locks, owner):
    for path in locks:
        if path.exists() and read_json(path).get("owner") == owner:
            path.unlink()


def require_branch(repo, state):
    if git(repo, "branch", "--show-current") != state["branch"]:
        raise Blocked(f"Resume in branch {state['branch']} at {state['repo']}; main must not be reset.")


def require_clean(repo):
    dirty = git(repo, "status", "--porcelain", "--untracked-files=all")
    if dirty:
        raise Blocked(f"Pending changes; no stash, reset or branch switch was performed:\n{dirty}")


def config_at(repo):
    if not (repo / ".shipit/config.json").exists() and (repo / ".sdd/config.json").exists():
        raise Blocked("Legacy .sdd/ contract; run /shipit:init to migrate it to .shipit/.")
    config = read_json(repo / ".shipit/config.json")
    if not isinstance(config, dict):
        raise Blocked(".shipit/config.json must be an object; run /shipit:init first.")
    return config


def routes(repo, provider):
    defaults = read_json(Path(__file__).resolve().parents[1] / "assets/models.json")
    selected = defaults[provider].copy()
    run_config = config_at(repo).get("run", {})
    if not isinstance(run_config, dict) or not isinstance(run_config.get("models", {}), dict):
        raise Blocked("run and run.models must be objects.")
    overrides = run_config.get("models", {}).get(provider, {})
    if not isinstance(overrides, dict) or set(overrides) - set(selected):
        raise Blocked("run.models must contain only sync, plan, implement, review, qa_check and handoff routes.")
    selected.update(overrides)
    for stage, route in selected.items():
        if (not isinstance(route, dict) or set(route) != {"model", "effort"}
                or not isinstance(route["model"], str) or not route["model"].strip()
                or route["effort"] not in {"low", "medium", "high", "xhigh", "max", "ultra"}):
            raise Blocked(f"Invalid model/effort pair for {provider}.{stage}.")
    return {"provider": provider, "routes": selected}


ALLOW_DEFAULT = ["branch", "commit", "push", "pr_body", "pr_ready", "tracker_status"]


def read_task(path):
    task = read_json(path)
    for field in ("key", "id", "url", "title", "description"):
        if not isinstance(task.get(field), str) or not task[field].strip():
            raise Blocked(f"Resolved task needs non-empty {field}.")
    if (not isinstance(task.get("acceptance_criteria"), list) or not task["acceptance_criteria"]
            or any(not isinstance(item, str) or not item.strip() for item in task["acceptance_criteria"])):
        raise Blocked("Task lacks acceptance criteria; clarify before preparing Git.")
    return task


def source_digest(task):
    return digest({key: task[key] for key in (
        "key", "id", "url", "title", "description", "acceptance_criteria")})


def require_branch_allowed(repo, message):
    if "branch" not in config_at(repo).get("handoff", {}).get("allow", ALLOW_DEFAULT):
        raise Blocked(message)


def new_state(repo, task, args, owner):
    require_branch_allowed(repo, "Preparing a task branch requires branch in handoff.allow.")
    if not args.branch or args.branch == "main":
        raise Blocked("A task branch distinct from main is required.")
    git(repo, "check-ref-format", "--branch", args.branch)
    if git(repo, "branch", "--list", args.branch):
        raise Blocked("Task branch already exists without a run record; inspect it before adopting it.")
    return {"version": 2, "issue_key": task["key"], "issue_url": task["url"],
            "repo": str(repo), "branch": args.branch, "source_digest": source_digest(task),
            "provider": args.provider, "routes": routes(repo, args.provider)["routes"],
            "owner": owner, "stage": "preparing", "status": "active",
            "base_sha": None, "artifacts": {}, "agents": [], "qa": []}


def resume(repo, state, task, args, run_dir):
    """Restore a saved run on its branch, optionally replanning; mutates state."""
    if (state["stage"] != "done" or args.replan_reason) and git(repo, "branch", "--show-current") != state["branch"]:
        require_clean(repo)
        git(repo, "switch", "--no-overwrite-ignore", state["branch"])
    if args.replan_reason:
        verify_pending(repo, state)
        reset_plan(state, args.replan_reason)
        state["source_digest"] = source_digest(task)
        write_json(run_dir / "task.json", task)
    if state["stage"] != "done":
        state["routes"] = routes(repo, args.provider)["routes"]
    verify_artifacts(state)
    verify_pending(repo, state)
    state["status"] = "active"


def fetch_main(repo):
    """Fetch main's remote and return its upstream tip without touching any checkout."""
    git(repo, "show-ref", "--verify", "refs/heads/main")
    upstream = git(repo, "for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)",
                   "refs/heads/main").split()
    if len(upstream) != 2 or upstream[1] != "refs/heads/main":
        raise Blocked("main needs an upstream tracking a remote main branch.")
    git(repo, "fetch", "--", upstream[0])
    return git(repo, "rev-parse", "main@{upstream}")


def prepare(repo, state, args, path):
    """Sync main and create the task branch; also finishes an interrupted preparation."""
    require_clean(repo)
    if state["base_sha"] is None:
        incoming = fetch_main(repo)
        # A linked worktree cannot check out main while another checkout holds it: branch from the fetched tip.
        if git_dir(repo, "--git-dir") == git_dir(repo, "--git-common-dir"):
            local = git(repo, "rev-parse", "refs/heads/main")
            if git(repo, "merge-base", local, incoming) != local:
                raise Blocked("main has local commits absent from upstream or has diverged; "
                              "no switch, merge or reset was performed.")
            branch = git(repo, "branch", "--show-current")
            previous = ["--detach", git(repo, "rev-parse", "HEAD")] if not branch else [branch]
            git(repo, "switch", "--no-overwrite-ignore", "main")
            try:
                git(repo, "merge", "--ff-only", "--no-overwrite-ignore", incoming)
            except Blocked:
                # A refused merge (an ignored file in the way) changed nothing: put the checkout back where it was.
                with contextlib.suppress(Blocked):
                    git(repo, "switch", "--no-overwrite-ignore", *previous)
                raise
        state["base_sha"] = incoming
        write_json(path, state)
    require_branch_allowed(repo, "Updated contract withholds branch in handoff.allow.")
    state["routes"] = routes(repo, args.provider)["routes"]
    if git(repo, "branch", "--list", state["branch"]):
        if git(repo, "rev-parse", state["branch"]) != state["base_sha"]:
            raise Blocked("An interrupted preparation left an unexpected task branch tip.")
        git(repo, "switch", "--no-overwrite-ignore", state["branch"])
    else:
        git(repo, "switch", "--no-overwrite-ignore", "-c", state["branch"], state["base_sha"])
    state.update(version=2, stage="sync_before", status="active")


def prepare_worktree(repo):
    """Copy or link ignored local files from the main checkout into a linked worktree; never overwrite."""
    common = git_dir(repo, "--git-common-dir")
    if git_dir(repo, "--git-dir") == common:
        return None
    config = config_at(repo)
    settings = config.get("worktree") or {}
    links = settings.get("link", [])
    if not isinstance(links, list) or any(not isinstance(name, str) or not name for name in links):
        raise Blocked("worktree.link must be a list of repository-relative paths.")
    source = common.parent if common.name == ".git" else None
    report = {"main": str(source) if source else None, "setup": settings.get("setup"),
              "copied": [], "linked": [], "skipped": []}
    if source is None:
        return report
    listed = git(source, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    wanted = [(name, False) for name in listed.split("\0")
              if name and not name.endswith("/") and Path(name).name.startswith(".env")]
    if (config.get("docs") or {}).get("pointer") == "CLAUDE.local.md":
        wanted.append(("CLAUDE.local.md", False))
    wanted += [(name, True) for name in links]
    if settings.get("share_graph") and (config.get("graph") or {}).get("out"):
        wanted.append((config["graph"]["out"].rstrip("/"), True))
    for name, link in wanted:
        origin, target = source / name, repo / name
        if Path(name).is_absolute() or ".." in Path(name).parts:
            report["skipped"].append({"path": name, "reason": "outside the checkout"})
        elif not os.path.lexists(origin):
            report["skipped"].append({"path": name, "reason": "missing in the main checkout"})
        elif not os.path.lexists(target):
            target.parent.mkdir(parents=True, exist_ok=True)
            if link:
                target.symlink_to(origin)
            else:
                shutil.copy2(origin, target)
            # Only ignored paths may stay: anything else enters the run's diff and could be committed.
            visible = git(repo, "status", "--porcelain", "--untracked-files=all", "--", name)
            if visible and link and git_ok(source, "check-ignore", "-q", "--", name):
                # A directory pattern (`out/`) never matches a symlink: ignore this exact path, as main already does.
                exclude = Path(git(repo, "rev-parse", "--git-path", "info/exclude"))
                exclude = exclude if exclude.is_absolute() else repo / exclude
                exclude.parent.mkdir(parents=True, exist_ok=True)
                text = exclude.read_text() if exclude.exists() else ""
                pattern = "/" + re.sub(r"([\\*?\[!#])", r"\\\1", name)
                # Append, never rewrite: another worktree's begin may be adding its own line at the same time.
                with exclude.open("a") as handle:
                    handle.write(("\n" if text and not text.endswith("\n") else "") + pattern + "\n")
                visible = git(repo, "status", "--porcelain", "--untracked-files=all", "--", name)
            if visible:
                target.unlink()
                report["skipped"].append({"path": name, "reason": "not ignored in this worktree"})
            else:
                report["linked" if link else "copied"].append(name)
    if settings.get("credentials") != "skip":
        # Without its key Rails reads credentials as nil, and the run fails far from the cause.
        encrypted = git(repo, "ls-files", "-z", "--", ":(glob)**/config/credentials.yml.enc",
                        ":(glob)**/config/credentials/*.yml.enc")
        for name in filter(None, encrypted.split("\0")):
            key = (str(Path(name).with_name("master.key")) if Path(name).name == "credentials.yml.enc"
                   else name.removesuffix(".yml.enc") + ".key")
            if key not in links and os.path.lexists(source / key) and not os.path.lexists(repo / key):
                report["skipped"].append({"path": key, "reason": "Rails credentials key not in worktree.link"})
    if settings.get("database") == "per_worktree":
        report["database"] = localize_databases(repo, report["skipped"])
    return report


DATABASE_FILES = ":(glob)**/config/database.yml"


def suffix_database_names(text, suffix):
    """Append suffix to every development/test `database:` name; SQLite files are already per checkout."""
    lines, section = text.splitlines(keepends=True), None
    for index, line in enumerate(lines):
        if re.match(r"[^\s#<]", line):
            section = line.split(":", 1)[0].strip()
        found = re.match(r"(\s+database:[ \t]*)(\S.*?)((?:[ \t]+#.*)?[ \t]*)(\r?\n)?$", line)
        if section in {"development", "test"} and found and "sqlite" not in found[2] and found[2].strip("\"'") != ":memory:":
            value = found[2]
            quoted = len(value) > 1 and value[0] == value[-1] and value[0] in "\"'"
            value = value[:-1] + suffix + value[-1] if quoted else value + suffix
            lines[index] = found[1] + value + found[3] + (found[4] or "")
    return "".join(lines)


def database_entries(repo):
    """(flag, path) per tracked database.yml this worktree localizes; "S" = skip-worktree. Empty in the
    main checkout or without `worktree.database: per_worktree`, so a developer's own flag is never touched."""
    if (git_dir(repo, "--git-dir") == git_dir(repo, "--git-common-dir")
            or (config_at(repo).get("worktree") or {}).get("database") != "per_worktree"):
        return []
    return [(entry[0], entry[2:]) for entry in
            git(repo, "ls-files", "-v", "-z", "--", DATABASE_FILES).split("\0") if entry]


def is_localized(repo, name):
    """True when the file is exactly the committed one with this worktree's suffix, i.e. holds no hidden edit."""
    expected = suffix_database_names(git(repo, "show", f":{name}"), database_suffix(repo))
    return (repo / name).read_text().rstrip("\n") == expected.rstrip("\n")


def database_suffix(repo):
    return "_" + re.sub(r"\W", "_", repo.name)


def require_databases_unedited(repo):
    """A localized database.yml hides edits from git: block instead of silently dropping the card's change."""
    for flag, name in database_entries(repo):
        if flag == "S" and not is_localized(repo, name):
            raise Blocked(f"{name} is localized for this worktree and git cannot see edits to it. Run "
                          f"`git update-index --no-skip-worktree -- {name}`, remove the `{database_suffix(repo)}` "
                          "suffixes from its database names, then revalidate.")


def localize_databases(repo, skipped):
    """Give this worktree its own databases. skip-worktree hides the edit from status, diff and `git add`,
    so it never reaches a commit."""
    suffix = database_suffix(repo)
    changed, localized = changed_paths(repo), []
    for flag, name in database_entries(repo):
        if flag == "S":
            localized.append(name)
        elif name in changed:
            skipped.append({"path": name, "reason": "changed by this run; databases stay shared until delivered"})
        else:
            path = repo / name
            text = path.read_text()
            updated = suffix_database_names(text, suffix)
            if updated == text:
                skipped.append({"path": name, "reason": "no development/test database name to suffix"})
                continue
            path.write_text(updated)
            git(repo, "update-index", "--skip-worktree", "--", name)
            localized.append(name)
    return localized


def restore_databases(repo):
    """Undo localize_databases so a merge or switch sees the committed file; a hidden edit is left alone."""
    for flag, name in database_entries(repo):
        if flag == "S" and is_localized(repo, name):
            git(repo, "update-index", "--no-skip-worktree", "--", name)
            git(repo, "checkout", "--", name)


def create_worktree(repo, name):
    """The linked worktree one card of a multi-card run works in, under worktree.root; reused when present."""
    if git_dir(repo, "--git-dir") != git_dir(repo, "--git-common-dir"):
        raise Blocked("Create card worktrees from the main checkout.")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        raise Blocked("A card worktree needs the card's ID as its name.")
    root = (config_at(repo).get("worktree") or {}).get("root") or "../worktrees/<repo.name>"
    path = (repo / root.replace("<repo.name>", repo.name) / slug).resolve()
    listed = {Path(line[len("worktree "):]).resolve()
              for line in git(repo, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")}
    if path in listed and path.is_dir():
        return {"path": str(path), "created": False}
    if os.path.lexists(path):
        raise Blocked(f"{path} exists and is not a worktree of this repository.")
    git(repo, "worktree", "prune")  # forget a worktree whose folder was deleted by hand
    git(repo, "worktree", "add", "--detach", str(path))
    return {"path": str(path), "created": True}


def begin(repo, args):
    task = read_task(args.task_file)
    run_dir, locks = locations(repo, task["key"])
    path = run_dir / "state.json"
    owner = uuid.uuid4().hex
    acquire(locks, owner, repo)
    state = None
    try:
        state = read_json(path) if path.exists() else None
        if state and state["repo"] != str(repo):
            raise Blocked(f"Run belongs to checkout {state['repo']}; continue it with --repo {state['repo']}.")
        if state and state["source_digest"] != source_digest(task) and not args.replan_reason:
            raise Blocked("Task scope changed. Reconcile the saved plan with the user before resuming.")
        if (state and state.get("version", 1) < 2 and state["stage"] not in {"qa", "done", "preparing"}
                and not args.replan_reason):
            raise Blocked("Legacy run lacks sync checkpoints. Reconcile existing delivery effects, then resume with --replan-reason.")
        # Switching or branching needs the committed database.yml; prepare_worktree localizes it again.
        restore_databases(repo)
        if state:
            state.update(owner=owner, provider=args.provider)
            if state["stage"] != "preparing":
                resume(repo, state, task, args, run_dir)
                write_json(path, state)
                output = {"mode": "resume", "state_path": str(path), **state,
                          "worktree": prepare_worktree(repo)}
                if state["stage"] in {"qa", "done"}:
                    output["qa_guide"] = qa_guide(state)
                return output
            if args.replan_reason:
                state["source_digest"] = source_digest(task)
                write_json(run_dir / "task.json", task)
        else:
            state = new_state(repo, task, args, owner)
            write_json(run_dir / "task.json", task)
            write_json(path, state)
        prepare(repo, state, args, path)
        write_json(path, state)
        return {"mode": "new", "state_path": str(path), **state, "worktree": prepare_worktree(repo)}
    except BaseException:
        try:
            # restore_databases ran above: never leave this worktree on the shared databases.
            with contextlib.suppress(Exception):  # the original failure is the one to report
                localize_databases(repo, [])
            if state and state.get("owner") == owner:
                state["status"] = "blocked"
                write_json(path, state)
        finally:
            release(locks, owner)
        raise


def verify_artifacts(state):
    for artifact in state["artifacts"].values():
        if file_digest(Path(artifact["path"])) != artifact["sha256"]:
            raise Blocked(f"Saved artifact changed or is missing: {artifact['path']}")


def verify_pending(repo, state):
    pending = state.get("pending")
    if not pending and state["stage"] in {"plan", "implement", "review", "sync_after", "qa_check"} and "owned_files" in state:
        owned = state["owned_files"]
        if changed_paths(repo) != set(owned) or any(file_digest(repo / name) != value for name, value in owned.items()):
            raise Blocked("Run-owned files changed since the last checkpoint; reconcile before resuming.")
    if pending:
        if file_digest(Path(pending["artifact"])) != pending["sha256"]:
            raise Blocked("Incomplete run report changed; reconcile ownership before resuming.")
        if (changed_paths(repo) != set(pending["files"])
                or any(file_digest(repo / name) != value for name, value in pending["files"].items())):
            raise Blocked("Incomplete run files changed; do not adopt user changes as run-owned.")


def capture_pending(repo, state, result_file):
    result = read_result(result_file)
    artifact = Path(result["artifact"]).resolve()
    files = result.get("files")
    if (result["status"] not in {"blocked", "failed"} or not artifact.is_file()
            or not isinstance(files, list) or set(files) != changed_paths(repo)):
        raise Blocked("Incomplete result needs a report and verified full run-owned manifest.")
    state["pending"] = {"artifact": str(artifact), "sha256": file_digest(artifact),
                        "files": {name: file_digest(repo / name) for name in files}}


def reset_plan(state, reason):
    state.setdefault("revisions", []).append({
        "reason": reason, "artifacts": state["artifacts"],
        "source_digest": state["source_digest"],
        "owned_files": state.get("pending", {}).get("files", state.get("owned_files", state.get("validated_files", {})))})
    state["artifacts"] = {}
    state.pop("pending", None)
    for counter in REPAIR_COUNTERS:
        state.pop(counter, None)
    state["stage"] = "sync_before"
    state["version"] = 2
    for key in ("validated_files", "validated_head", "validated_diff", "validated_tree", "delivery_files"):
        state.pop(key, None)


REPAIR_COUNTERS = ("review_repairs", "qa_check_repairs")
BUILT_STAGES = ("implement", "review", "sync_after", "qa_check", "handoff")


def reopen_implementation(repo, state):
    """Invalidate builder, review, final sync, automatic QA and delivery evidence; the current diff becomes run-owned."""
    state["owned_files"] = {name: file_digest(repo / name) for name in changed_paths(repo)}
    for counter in REPAIR_COUNTERS:
        state.pop(counter, None)
    for stage in BUILT_STAGES:
        state["artifacts"].pop(stage, None)


def update(repo, state, reason):
    """Merge the fetched upstream main into a delivered task branch without committing it."""
    if state["stage"] not in {"qa", "done"}:
        raise Blocked("Updating with main applies only to a delivered run.")
    # A merge refuses to touch a skip-worktree file it changes: merge the committed one, then localize again.
    localized = [name for flag, name in database_entries(repo) if flag == "S"]
    restore_databases(repo)
    try:
        require_clean(repo)
        if git(repo, "branch", "--show-current") != state["branch"]:
            git(repo, "switch", "--no-overwrite-ignore", state["branch"])
        state["routes"] = routes(repo, state["provider"])["routes"]
        incoming = fetch_main(repo)
        if git_ok(repo, "merge-base", "--is-ancestor", incoming, "HEAD"):
            raise Blocked("The task branch already contains the latest main.")
        if (git_ok(repo, "rev-parse", "--verify", "--quiet", "@{upstream}")
                and not git_ok(repo, "merge-base", "--is-ancestor", "@{upstream}", "HEAD")):
            raise Blocked("The remote task branch has commits this checkout lacks; reconcile delivery first.")
        merged = subprocess.run(["git", "-C", str(repo), "merge", "--no-ff", "--no-commit",
                                 "--no-overwrite-ignore", incoming], capture_output=True, text=True)
        if not git_ok(repo, "rev-parse", "--verify", "--quiet", "MERGE_HEAD"):
            raise Blocked(f"git merge: {merged.stderr.strip() or merged.stdout.strip()}")
        conflicts = sorted(filter(None, git(repo, "diff", "--name-only", "--diff-filter=U", "-z").split("\0")))
        state.setdefault("updates", []).append({"reason": reason, "upstream": incoming, "conflicts": conflicts})
        state["stage"] = "implement"
    finally:
        if localized:
            localize_databases(repo, [])
    reopen_implementation(repo, state)


def changed_paths(repo):
    tracked = git(repo, "diff", "--name-only", "--no-renames", "-z", "HEAD")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    return set(filter(None, tracked.split("\0") + untracked.split("\0")))


def proposed_tree(repo, files, base=None):
    index = Path(git(repo, "rev-parse", "--git-path", "index"))
    if not index.is_absolute():
        index = repo / index
    with tempfile.TemporaryDirectory(prefix="shipit-index-") as directory:
        temporary = Path(directory) / "index"
        env = {**os.environ, "GIT_INDEX_FILE": str(temporary)}
        if base is not None:
            git(repo, "read-tree", base, env=env)
        elif index.exists():
            shutil.copy2(index, temporary)
        else:
            git(repo, "read-tree", "HEAD", env=env)
        indexed = set(git(repo, "ls-files", "--cached", "-z", env=env).split("\0"))
        stage_paths = sorted(name for name in files if name in indexed or os.path.lexists(repo / name))
        if stage_paths:
            git(repo, "--literal-pathspecs", "add", "--all", "--", *stage_paths, env=env)
        return git(repo, "write-tree", env=env)


def verify_validation(repo, state):
    for name, expected in state.get("validated_files", {}).items():
        if file_digest(repo / name) != expected:
            raise Blocked(f"Validated file changed: {name}. Return to implementation.")
    if changed_paths(repo) - set(state.get("validated_files", {})):
        raise Blocked("Unvalidated paths appeared after the builder finished.")
    if not state.get("validated_tree"):
        raise Blocked("Validated tree snapshot missing. Return to implementation.")
    delivery_files = state.get("delivery_files", state["validated_files"])
    staged = set(filter(None, git(repo, "diff", "--cached", "--name-only", "-z").split("\0")))
    if staged - set(delivery_files):
        raise Blocked("Excluded or unvalidated paths are staged; do not commit them.")
    base = state["validated_head"] if "delivery_files" in state else None
    if proposed_tree(repo, delivery_files, base) != state["validated_tree"]:
        raise Blocked("Validated tree changed. Return to implementation.")
    if git(repo, "rev-parse", "HEAD") == state.get("validated_head"):
        if digest(git(repo, "diff", "--binary", "HEAD")) != state.get("validated_diff"):
            raise Blocked("Validated diff changed. Return to implementation.")
    else:
        if git(repo, "merge-base", state["validated_head"], "HEAD") != state["validated_head"]:
            raise Blocked("HEAD no longer contains the validated commit; history was rewritten. Reconcile delivery.")
        if git(repo, "rev-parse", "HEAD^{tree}") != state["validated_tree"]:
            raise Blocked("Committed tree differs from the validated manifest. Reconcile delivery.")


def qa_guide(state):
    """QA sections of the final delivery report, so a delivered run never reruns to find them."""
    artifact = state["artifacts"].get("sync_after") or state["artifacts"].get("implement")
    if not artifact:
        return None
    path = Path(artifact["path"])
    lines, keep = [], False
    for line in path.read_text().splitlines() if path.is_file() else []:
        if line == "## PR Preparation":
            break  # the PR body repeats the steps; the report's own sections come first
        if line.startswith("## "):
            keep = line[3:].strip().upper().startswith("QA")
        if keep:
            lines.append(line)
    return {"report": str(path), "steps": "\n".join(lines).strip() or None}


def origin_slug(repo):
    """`owner/repo` of a github.com origin, or None when origin is elsewhere or unset."""
    url = subprocess.run(["git", "-C", str(repo), "config", "--get", "remote.origin.url"],
                         capture_output=True, text=True).stdout.strip()
    # shortcut: SSH host aliases and GitHub Enterprise hosts read as unknown, so a bare #n passes;
    # match the configured host once such a remote shows up.
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url)
    return match and match[1].lower()


def require_pr_body(path, issue_key="", repo=None):
    """Delivery publishes `## PR Preparation`, so it must hold a template body, not a report."""
    lines = Path(path).read_text().splitlines()
    if "## PR Preparation" not in lines:
        raise Blocked("Delivery report needs a final `## PR Preparation` section holding the PR body "
                      "from pr-description-template.md; the report itself is never the body.")
    headings = [line for line in lines[lines.index("## PR Preparation") + 1:] if line.startswith("## ")]
    if "## Validation" not in headings:
        raise Blocked("PR Preparation body needs the template's `## Validation` heading "
                      "(and `## Review notes` when applicable), not bold labels or `Validation:` prose.")
    extra = [heading for heading in headings
             if heading not in {"## Review notes", "## Merge danger", "## Validation", "## QA steps"}]
    if extra:
        raise Blocked(f"PR Preparation body carries report sections {extra}; "
                      "keep only the pr-description-template.md body as the report's last section.")
    # The report stays under .git where no reviewer can open it, so the body shows the steps, never points at them.
    start = lines.index("## PR Preparation")
    steps, keep = [], False
    for line in lines[:start]:
        if line.startswith("## "):
            keep = line[3:].strip().upper().startswith("QA STEPS")
        elif keep and line.strip():
            steps.append(line.strip())
    body = lines[start + 1:]
    qa = body[body.index("## QA steps") + 1:] if "## QA steps" in body else []
    # Visible means before any collapsed block or the next section.
    shown = {line.strip() for line in itertools.takewhile(
        lambda line: not line.startswith("## ") and not line.strip().startswith("<details"), qa)}
    missing = [step for step in steps if step not in shown]
    if missing:
        raise Blocked(f"PR Preparation body must copy the report's QA steps verbatim into a visible "
                      f"`## QA steps` section, not collapsed or linked; missing: {missing[0]!r}"
                      + (f" and {len(missing) - 1} more" if len(missing) > 1 else ""))
    if issue_key.startswith("github-issues:"):
        match = re.fullmatch(r"github-issues:([\w.-]+/[\w.-]+):(\d+)", issue_key)
        if not match:
            raise Blocked(f"Issue key {issue_key!r} must be github-issues:<owner>/<repo>:<number>.")
        slug, number = match.groups()
        # A bare #n resolves against the PR's repo, so it only names this issue when origin is that repo.
        same_repo = repo is None or origin_slug(repo) in {None, slug.lower()}
        ref = f"#{number}" if same_repo else f"{slug}#{number}"
        prefix = rf"(?:{re.escape(slug)})?" if same_repo else re.escape(slug)
        target = rf"{prefix}#{number}|https://github\.com/{re.escape(slug)}/issues/{number}"
        body = "\n".join(lines[lines.index("## PR Preparation") + 1:])
        # Only a closing keyword makes GitHub link the PR and close the issue on merge.
        if not re.search(rf"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+(?:{target})\b", body, re.I):
            raise Blocked(f"PR Preparation body needs `Closes {ref}` on its own line so GitHub links "
                          "the PR to the issue and closes it on merge; a URL or bare reference does neither.")


def context_check(repo, state, run_dir):
    """Advance past sync_before without a subagent when the committed baseline proves the context current."""
    if state["stage"] != "sync_before":
        raise Blocked("Context check is only applicable before planning.")
    helper = Path(__file__).resolve().parents[2] / "sync/scripts/context_state.py"
    probe = subprocess.run([sys.executable, str(helper), "--repo", str(repo), "inspect"],
                           capture_output=True, text=True)
    try:
        inspected = json.loads(probe.stdout)
    except ValueError as exc:
        raise Blocked(f"context_state.py inspect: {probe.stderr.strip() or probe.stdout.strip()}") from exc
    config = config_at(repo)
    graph = config.get("graph") or {}
    # A removed tool invalidates command evidence even when no source changed; sync would catch it.
    tools = {}
    for value in [*config.get("commands", {}).values(),
                  *(graph.get(key) for key in ("query", "explain", "path", "update"))]:
        if isinstance(value, str) and value.strip():
            token = value.split()[0]
            tools[token] = bool(shutil.which(token)) or (repo / token).is_file()
    missing = sorted(name for name, present in tools.items() if not present)
    report = {"inspect": inspected, "executables": tools}
    if inspected.get("status") != "unchanged" or missing:
        reason = (f"executables missing: {', '.join(missing)}" if missing
                  else f"context {inspected.get('status', 'unknown')}; dispatch shipit:sync before-plan")
        return {"skipped": False, "reason": reason, **report}
    artifact = run_dir / "sync_before-skipped.md"
    artifact.write_text("# Context check\n\nsync-before skipped: the committed baseline matches the checkout "
                        "and every configured executable is present.\n\n```json\n"
                        + json.dumps(report, indent=2) + "\n```\n")
    state["artifacts"]["sync_before"] = {"path": str(artifact), "sha256": file_digest(artifact)}
    state["owned_files"] = {name: file_digest(repo / name) for name in changed_paths(repo)}
    state["agents"].append({"stage": "sync_before", "agent_id": None, "requested": None,
                            "effective": None, "skipped": "context unchanged"})
    state["stage"] = "plan"
    return {"skipped": True, "artifact": str(artifact), **report}


def checkpoint(repo, state, args):
    expected = {"sync_before": "plan", "plan": "implement", "implement": "review",
                "review": "sync_after", "sync_after": "qa_check", "qa_check": "handoff", "handoff": "qa"}
    if state["stage"] != args.stage:
        raise Blocked(f"Expected stage {state['stage']}, received {args.stage}.")
    result = read_result(args.result_file)
    if result.get("status") != "completed":
        raise Blocked("A blocked/failed subagent cannot advance the workflow.")
    artifact = Path(result.get("artifact", "")).resolve()
    if not artifact.is_file():
        raise Blocked("The subagent must write its artifact before reporting completion.")
    requested = result.get("requested", {})
    effective = result.get("effective", {})
    if not requested.get("model") or not requested.get("effort"):
        raise Blocked("Record the requested model and effort.")
    if requested != state["routes"]["sync" if args.stage.startswith("sync_") else args.stage]:
        raise Blocked("Requested model/effort differs from this run's configured route.")
    if effective.get("model") and effective["model"] != requested["model"]:
        raise Blocked("Effective model differs from the configured route.")
    if effective.get("effort") and effective["effort"] != requested["effort"]:
        raise Blocked("Effective effort differs from the configured route.")
    if args.stage in {"sync_before", "plan", "review", "sync_after", "qa_check"} and result.get("blockers") != []:
        raise Blocked("The stage must explicitly report no unresolved blockers.")
    if args.stage == "sync_after" and str(artifact) == state["artifacts"]["implement"]["path"]:
        raise Blocked("Final sync must write a separate delivery report; preserve builder evidence.")
    if args.stage == "sync_after" and "pr_body" in config_at(repo).get("handoff", {}).get("allow", ALLOW_DEFAULT):
        require_pr_body(artifact, state["issue_key"], repo)
    if args.stage.startswith("sync_"):
        if result.get("context_status") not in {"current", "updated"}:
            raise Blocked("Sync needs current or updated context; partial/unknown context cannot advance.")
        if result.get("requires_revalidation") is not False:
            raise Blocked("Sync must resolve required revalidation before advancing.")
        if result.get("files") is None or set(result["files"]) != changed_paths(repo):
            raise Blocked("Sync manifest must exactly match current changes, including prior run-owned files.")
        checks = result.get("validation", [])
        if not checks or any(check["exit_code"] != 0 for check in checks):
            raise Blocked("Sync needs successful executed context validation.")
    if args.stage in {"implement", "sync_after"}:
        checks = result.get("validation", [])
        if not checks or any(check["exit_code"] != 0 for check in checks):
            raise Blocked("Implementation needs executed validation commands with exit code 0.")
        files = result.get("files")
        if files is None:
            raise Blocked("Implementation result needs a files manifest.")
        if set(files) != changed_paths(repo):
            raise Blocked("Implementation manifest must exactly match the current diff and untracked files.")
        require_databases_unedited(repo)
        if args.stage == "implement" and git_ok(repo, "rev-parse", "--verify", "--quiet", "MERGE_HEAD"):
            for name in state.get("updates", [{}])[-1].get("conflicts", []):
                path = repo / name
                if path.is_file() and any(line.startswith(("<<<<<<< ", ">>>>>>> "))
                                          for line in path.read_text(errors="replace").splitlines()):
                    raise Blocked(f"Unresolved merge conflict in {name}.")
        state["validated_files"] = {name: file_digest(repo / name) for name in files}
        state["validated_head"] = git(repo, "rev-parse", "HEAD")
        state["validated_diff"] = digest(git(repo, "diff", "--binary", "HEAD"))
        plans = [state["artifacts"].get("plan", {})] + [
            revision["artifacts"].get("plan", {}) for revision in state.get("revisions", [])]
        plan_paths = {Path(plan["path"]).resolve() for plan in plans if plan.get("path")}
        state["delivery_files"] = [name for name in files if (repo / name).resolve() not in plan_paths]
        state["validated_tree"] = proposed_tree(repo, state["delivery_files"], state["validated_head"])
    if args.stage == "handoff" and result.get("delivery_status") not in {"completed", "skipped"}:
        raise Blocked("A partial/blocked delivery remains at handoff for reconciliation.")
    if args.stage.startswith("sync_"):
        state["routes"] = routes(repo, state["provider"])["routes"]
    if args.stage != "handoff":
        state["owned_files"] = {name: file_digest(repo / name) for name in changed_paths(repo)}
    state["artifacts"][args.stage] = {"path": str(artifact), "sha256": file_digest(artifact)}
    state.pop("pending", None)
    state["agents"].append({"stage": args.stage, "agent_id": result.get("agent_id"),
                            "requested": requested, "effective": effective or None})
    state["stage"] = expected[args.stage]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    commands = parser.add_subparsers(dest="command", required=True)
    route = commands.add_parser("routes")
    route.add_argument("--provider", choices=["anthropic", "openai"], required=True)
    start = commands.add_parser("begin")
    start.add_argument("--task-file", required=True)
    start.add_argument("--branch")
    start.add_argument("--provider", choices=["anthropic", "openai"], required=True)
    start.add_argument("--replan-reason", help="Explicitly reconcile an approved scope/artifact correction")
    tree = commands.add_parser("worktree")
    tree.add_argument("--name", required=True, help="The card's ID; names its worktree folder")
    status = commands.add_parser("status")
    status.add_argument("--issue-key", required=True)
    for command in ("checkpoint", "context", "pause", "qa", "verify", "replan", "repair", "update"):
        sub = commands.add_parser(command)
        sub.add_argument("--issue-key", required=True)
        sub.add_argument("--owner", required=True)
        if command == "checkpoint":
            sub.add_argument("--stage", choices=["sync_before", "plan", "implement", "review", "sync_after", "qa_check", "handoff"], required=True)
            sub.add_argument("--result-file", required=True)
        elif command in {"pause", "replan", "repair", "update"}:
            sub.add_argument("--reason", required=True)
            if command in {"pause", "repair", "replan"}:
                sub.add_argument("--result-file", help="Save a verified incomplete child's report and owned files", required=command == "repair")
            if command == "repair":
                sub.add_argument("--user-decision", help="The user's explicit decision allowing another review or QA repair round")
        elif command == "qa":
            sub.add_argument("--outcome", choices=["pass", "fail", "blocked"], required=True)
            sub.add_argument("--feedback", required=True)
    args = parser.parse_args()
    repo = Path(git(Path(args.repo).resolve(), "rev-parse", "--show-toplevel"))
    if args.command == "routes":
        output = routes(repo, args.provider)
    elif args.command == "begin":
        output = begin(repo, args)
    elif args.command == "worktree":
        output = create_worktree(repo, args.name)
    else:
        run_dir, locks = locations(repo, args.issue_key)
        state_path = run_dir / "state.json"
        if args.command == "status" and not state_path.exists():
            print(json.dumps({"mode": "new", "issue_key": args.issue_key}))
            return
        state = read_json(state_path)
        if state["repo"] != str(repo) and args.command != "status":
            raise Blocked(f"Run belongs to checkout {state['repo']}; continue it with --repo {state['repo']}.")
        if args.command != "status":
            require_owner(state, locks, args.owner)
            if args.command == "pause":
                if args.result_file:
                    capture_pending(repo, state, args.result_file)
                state.update(status="paused", reason=args.reason)
            elif args.command == "update":
                verify_artifacts(state)
                update(repo, state, args.reason)
            else:
                require_branch(repo, state)
                if args.command == "replan":
                    if args.result_file:
                        capture_pending(repo, state, args.result_file)
                    verify_pending(repo, state)
                    reset_plan(state, args.reason)
                else:
                    verify_artifacts(state)
                if args.command == "repair":
                    if state["stage"] not in {"review", "sync_after", "qa_check"}:
                        raise Blocked("Repair is only applicable after review, implementation sync or automatic QA failed.")
                    if state["stage"] in {"review", "qa_check"}:
                        counter = f"{state['stage']}_repairs"
                        if state.get(counter, 0) >= 1 and not args.user_decision:
                            found = "Must-fix review findings" if state["stage"] == "review" else "Failed QA criteria"
                            raise Blocked(f"{found} persisted after one repair round; "
                                          "pause and ask the user, then repair with --user-decision.")
                        state[counter] = state.get(counter, 0) + 1
                    capture_pending(repo, state, args.result_file)
                    state.setdefault("repairs", []).append({"reason": args.reason, "stage": state["stage"],
                        "user_decision": args.user_decision,
                        "artifacts": {key: state["artifacts"][key] for key in BUILT_STAGES[:-1] if key in state["artifacts"]}})
                    for key in BUILT_STAGES:
                        state["artifacts"].pop(key, None)
                    state["stage"] = "implement"
                elif args.command == "context":
                    output_extra = context_check(repo, state, run_dir)
                elif args.command == "verify":
                    if state["stage"] not in {"review", "sync_after", "qa_check", "handoff"}:
                        raise Blocked("Validation verification is only applicable before delivery.")
                    verify_validation(repo, state)
                elif args.command == "checkpoint":
                    # Reviewer and QA are read-only: what they approved must be exactly what the builder validated.
                    if args.stage in {"review", "qa_check", "handoff"}:
                        verify_validation(repo, state)
                    checkpoint(repo, state, args)
                elif args.command == "qa":
                    if state["stage"] != "qa":
                        raise Blocked("Human QA can only be recorded after handoff.")
                    state["qa"].append({"outcome": args.outcome, "feedback": args.feedback})
                    if args.outcome == "pass":
                        state["stage"] = "done"
                    elif args.outcome == "fail":
                        if state.get("version", 1) < 2:
                            reset_plan(state, "Legacy QA repair requires synchronized context")
                        else:
                            state["stage"] = "implement"
                        reopen_implementation(repo, state)
            write_json(state_path, state)
            if args.command == "pause":
                release(locks, args.owner)
        output = {"state_path": str(state_path), **state}
        if args.command == "context":
            output["context"] = output_extra
        if state["stage"] in {"qa", "done"}:
            output["qa_guide"] = qa_guide(state)
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (Blocked, OSError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        sys.exit(1)
