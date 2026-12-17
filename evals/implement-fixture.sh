# Sourced by the implement-* cases' scaffold.sh: stages a shipit-initialized repo
# in the run's working directory so code-implement meets the contract it reads.

# contract <test_one JSON> <test_all JSON> <framework JSON> <test kind>...
contract() {
  local test_one=$1 test_all=$2 framework=$3; shift 3
  mkdir -p .shipit/rules/tests
  cat > .shipit/config.json <<JSON
{
  "shipit_version": "0.36.1",
  "handoff": { "allow": [] },
  "repo": { "name": "fixture", "default_branch": "main", "remote": "origin" },
  "language": { "plan": "en", "task": "en", "pr": "en", "code": "en" },
  "docs": { "agent_docs": [], "pointer": "AGENTS.md", "owned_by_shipit": [".shipit/"] },
  "stack": { "languages": ["ruby"], "frameworks": [$framework], "package_manager": null },
  "commands": {
    "setup": null, "test_all": $test_all, "test_one": $test_one, "lint": null,
    "lint_fix": null, "typecheck": null, "security": null, "coverage_gate": null,
    "build": null
  },
  "commands_verified": {},
  "paths": { "plans": ".shipit/plans", "tasks": ".shipit/tasks", "rules": ".shipit/rules",
             "src": ["app", "lib"], "tests": ["test"] },
  "tests": { "framework": "minitest", "location": "mirrored", "naming": "*_test.rb",
             "kinds": [], "coverage_gates_merge": false },
  "layers": [{ "key": "app", "dirs": ["app", "lib"], "test_kind": "unit",
               "rule": ".shipit/rules/app.md", "exemplar": null }],
  "tracker": { "adapter": "none" },
  "graph": null,
  "markers": { "debt": "ponytail:" },
  "worktree": { "enabled": false },
  "qa": { "serve": null, "url": null },
  "unknown": []
}
JSON
  printf '# Conventions\n\nRuby, two-space indent. Plain imperative commit subjects.\n' > .shipit/conventions.md
  printf '# Layer: app\n\nOne class per file, named after the file. Errors return `[status, { error: message }]`.\n' > .shipit/rules/app.md
  local kind
  for kind in "$@"; do
    printf '# Test kind: %s\n\nFramework: `minitest`. One `*_test.rb` per class under `test/`; one assertion per behaviour.\n' "$kind" > ".shipit/rules/tests/$kind.md"
  done
}

commit() {
  printf '.shipit/plans/\n.shipit/tasks/\n' > .git-exclude
  git init -q -b main . && cat .git-exclude >> .git/info/exclude && rm .git-exclude
  git add -A && git -c user.name=eval -c user.email=eval@example.invalid commit -qm 'Initial commit'
}
