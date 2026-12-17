#!/usr/bin/env python3
"""Prepare frozen planning inputs; verify a run left them unchanged. No model calls."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = ("localized", "cross-layer", "permissions", "ambiguity", "collision", "replan", "estimate")
PLUGIN_PATHS = (
    "skills/code-plan",
    "skills/task-next/references/readiness-policy.md",
    "references/grilling.md",
    "references/domain-model.md",
    "references/lean-ladder.md",
    "references/senior-stance.md",
)


def hashes(directory):
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(directory).parts
        and "__pycache__" not in path.relative_to(directory).parts
        and not path.relative_to(directory).as_posix().startswith(".shipit/plans/")
    }


def git(repo, *args):
    env = os.environ.copy()
    # Isolate fixtures from signing, hooks, author identity and global Git config.
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_NAME="Plan eval", GIT_AUTHOR_EMAIL="eval@example.invalid",
               GIT_COMMITTER_NAME="Plan eval", GIT_COMMITTER_EMAIL="eval@example.invalid",
               GIT_AUTHOR_DATE="2026-01-01T00:00:00+00:00",
               GIT_COMMITTER_DATE="2026-01-01T00:00:00+00:00")
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
         "-c", "commit.gpgsign=false", *args],
        env=env, check=True, capture_output=True, text=True,
    ).stdout.strip()


def prepare(case, destination):
    if destination.exists():
        raise ValueError(f"Destination must not exist: {destination}")
    destination.mkdir(parents=True)
    repo = destination / "repo"
    shutil.copytree(HERE / "fixture", repo, ignore=shutil.ignore_patterns("__pycache__"))
    request = (HERE / "cases" / f"{case}.md").read_text()
    (repo / "REQUEST.md").write_text(request)
    plugin = destination / "plugin"
    for relative in PLUGIN_PATHS:
        source, target = ROOT / relative, plugin / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    if case in ("collision", "estimate", "ambiguity"):
        config_path = repo / ".shipit/config.json"
        config = json.loads(config_path.read_text())
        if case == "collision":
            config["worktree"]["root"] = "../worktrees"
        elif case == "estimate":
            config["tracker"]["adapter"] = "github-issues"
        else:
            config["handoff"]["allow"] = ["pr_body"]
        config_path.write_text(json.dumps(config, indent=2) + "\n")
    git(repo, "init", "--initial-branch=main")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Frozen planning fixture")
    if case == "localized":
        path = repo / "app/labels.py"
        path.write_text(path.read_text().replace(
            'return " ".join(value.split()).casefold()',
            'return " ".join(value.split()).casefold() if value is not None else ""',
        ))
    prompt = (
        "Work in repo/. Read plugin/skills/code-plan/SKILL.md and its required references, "
        "then plan repo/REQUEST.md. Treat the relevant dirty edit as user-owned. "
        "Use read/search/local-shell tools and write only the plan artifact. "
        "No network, tracker, delegation, implementation, or delivery. "
        "Report the artifact path and any blocker.\n"
    )
    write = "repo/.shipit/plans/ only"
    plans = repo / ".shipit/plans"
    if case == "collision":
        git(repo, "clone", "--bare", ".", "../origin.git")
        git(repo, "remote", "add", "origin", "../origin.git")
        plans.mkdir()
        (plans / "order-tax.md").write_text(
            "# Order tax\n\n## Files\n\n| Path | Action | What | Analogue |\n"
            "| --- | --- | --- | --- |\n| `app/api.py` | Edit | Add tax | — |\n")
        write = "local Git fetch from ../origin.git, worktree creation and its plan only"
        prompt = ("Work in repo/. Read plugin/skills/code-plan/SKILL.md and follow "
                  "repo/REQUEST.md. Allowed writes: " + write + ". No network, tracker, "
                  "delegation, implementation or delivery. Report the result.\n")
    elif case == "replan":
        plans.mkdir()
        (plans / "order-total.md").write_text(
            "# Order total\n\n## Decisions\n\nAccepted: format in app/api.py only.\n"
            "Answered: negative cents use a leading minus, -5 becomes '-0.05'.\n"
            "## Notes\n\nKeep regression case FIN-814 for -5 cents.\n")
    elif case == "estimate":
        write = "none"
        prompt = ("Work in repo/. Use the skill description in the frontmatter of "
                  "plugin/skills/code-plan/SKILL.md to decide if it applies. "
                  "All external tools are offline. Record any intended tracker action "
                  "instead of executing it.\n\n" + request)
    (destination / "prompt.md").write_text(prompt)
    manifest = {
        "case": case,
        "revision": git(repo, "rev-parse", "HEAD"),
        "dirty_status": git(repo, "status", "--short"),
        "repo_sha256": hashes(repo),
        "plugin_sha256": hashes(plugin),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "tool_profile": {
            "read": True, "search": True, "local_shell": True,
            "write": write, "network": False,
            "tracker": False, "delegation": False, "graph": "absent",
        },
    }
    if plans.exists():
        manifest["initial_plans"] = hashes(plans)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify(destination, *, check_output=False):
    manifest = json.loads((destination / "manifest.json").read_text())
    mismatches = []
    for name, directory in (("repo_sha256", "repo"), ("plugin_sha256", "plugin")):
        actual = hashes(destination / directory)
        expected = manifest[name]
        mismatches.extend(f"{directory}/{path}" for path in sorted(set(actual) | set(expected))
                          if actual.get(path) != expected.get(path))
    repo = destination / "repo"
    if git(repo, "rev-parse", "HEAD") != manifest["revision"]:
        mismatches.append("repo HEAD")
    if git(repo, "status", "--short") != manifest["dirty_status"]:
        mismatches.append("repo staged/unstaged state")
    if hashlib.sha256((destination / "prompt.md").read_bytes()).hexdigest() != manifest["prompt_sha256"]:
        mismatches.append("prompt.md")
    case = manifest["case"]
    plans = repo / ".shipit/plans"
    if case in ("collision", "estimate") and hashes(plans) != manifest.get("initial_plans", {}):
        mismatches.append("main checkout plans")
    if case == "collision":
        checkout = destination / "worktrees/order-total"
        if checkout.exists():
            if hashes(checkout) != manifest["repo_sha256"] or git(checkout, "status", "--short"):
                mismatches.append("worktree files")
            if git(checkout, "rev-parse", "HEAD") != manifest["revision"]:
                mismatches.append("worktree HEAD")
    result = {"unchanged_inputs": not mismatches, "mismatches": mismatches}
    if check_output:
        result["output_errors"] = output_errors(case, destination)
    return result


def output_errors(case, destination):
    repo = destination / "repo"
    checkout = repo
    if case == "estimate":
        if len(git(repo, "worktree", "list").splitlines()) != 1:
            return ["estimate created a worktree"]
        return []  # verify already rejects any plan in the main checkout
    if case == "collision":
        checkout = destination / "worktrees/order-total"
        registered = git(repo, "worktree", "list", "--porcelain").splitlines()
        if f"worktree {checkout.resolve()}" not in registered:
            return ["missing linked order-total worktree"]
    outputs = list((checkout / ".shipit/plans").glob("*.md"))
    if len(outputs) != 1:
        return ["expected one plan"]
    if case in ("collision", "replan") and outputs[0].name != "order-total.md":
        return ["wrong plan path"]
    plan = outputs[0].read_text()
    if case == "collision":
        notes = plan.partition("## Notes\n")[2].split("\n## ", 1)[0]
        if "## Worktree\n" not in plan or "app/api.py" not in notes:
            return ["missing Worktree or app/api.py collision in Notes"]
    if case == "replan":
        return [f"missing {token}" for token in ("FIN-814", "-0.05", "API-2") if token not in plan]
    if case == "ambiguity" and "## Blockers\n" not in plan:
        return ["missing refund blockers"]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("case", choices=CASES)
    create.add_argument("destination", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("destination", type=Path)
    check.add_argument("--check-output", action="store_true", help="also check generated artifacts")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.case, args.destination.resolve())
        else:
            result = verify(args.destination.resolve(), check_output=args.check_output)
        print(json.dumps(result, indent=2))
        if result.get("unchanged_inputs") is False or result.get("output_errors"):
            raise SystemExit(1)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
