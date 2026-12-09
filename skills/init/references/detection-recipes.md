# Detection Recipes

For first init, run in order. Sync loads affected recipes only, preserving existing preferences per its reconciliation policy. Each recipe names what to look for and what evidence to record.
Do not improvise a detection this file does not describe — an invented convention
is worse than an `unknown`.

Evidence format everywhere: `path:line`, or the command plus its exit code.

## 1 — Root, default branch, remote

```bash
git rev-parse --show-toplevel
git rev-parse --abbrev-ref origin/HEAD 2>/dev/null   # → origin/main
git remote
```

No `origin/HEAD` → try `git symbolic-ref refs/remotes/origin/HEAD`, then fall
back to the current branch and record it as an assumption, not a fact.

## 2 — Language, runtime, package manager

Match manifests, then pin the manager by lockfile. A repo can hit several rows;
record all of them.

| Manifest | Language | Manager decided by |
| --- | --- | --- |
| `Gemfile` | Ruby | `Gemfile.lock` → bundler |
| `package.json` | JS/TS | `yarn.lock` → yarn · `pnpm-lock.yaml` → pnpm · `package-lock.json` → npm · `bun.lockb` → bun |
| `pyproject.toml` / `requirements.txt` | Python | `uv.lock` → uv · `poetry.lock` → poetry · `Pipfile.lock` → pipenv · else pip |
| `go.mod` | Go | go modules |
| `Cargo.toml` | Rust | cargo |
| `composer.json` | PHP | composer |
| `mix.exs` | Elixir | mix |
| `pom.xml` / `build.gradle{,.kts}` | Java/Kotlin | maven / gradle |
| `*.csproj` / `*.sln` | C# | dotnet |
| `deno.json{,c}` | TS | deno |

Runtime versions come from the pinning file, not from what is installed:
`.ruby-version`, `.node-version`, `.nvmrc`, `.tool-versions`, `mise.toml`,
`engines` in `package.json`, `rust-toolchain.toml`. Record the file.

Frameworks: infer only from a declared dependency, never from directory names.
`rails` in the Gemfile is evidence; an `app/` directory is not.

## 3 — Commands, by authority

Highest authority wins. Stop at the first source that yields a command for a key.

1. **CI config** — the only place the commands are proven to run:
   `.github/workflows/*.y*ml`, `.gitlab-ci.yml`, `.circleci/config.yml`,
   `azure-pipelines.yml`, `Jenkinsfile`, `.buildkite/`.
2. **Task runner** — `Makefile` targets, `Justfile`, `Rakefile`, `Taskfile.yml`,
   `scripts` in `package.json`, `[tool.poe]`/`[project.scripts]`.
3. **Binstubs / scripts dir** — `bin/*`, `script/*`. Executable and non-empty only.
4. **Nothing else.** A command that appears only in a README or an agent doc is a
   *candidate to verify*, never a source. If verification fails it is `null`.

Keys to fill: `setup`, `test_all`, `test_one`, `lint`, `lint_fix`, `typecheck`,
`security`, `coverage_gate`, `build`.

`test_one` must carry the `{path}` placeholder. `coverage_gate` may carry
`{base}`. Substitution happens at call time; never bake a branch name in.

Also record `ci.config` (the file) and `ci.required_jobs` (job names that gate
the merge), so `pr-fix` knows which failures matter.

## 4 — Command verification (mandatory)

For each candidate, in this order:

1. Does the executable resolve? For a binstub, is it present and executable?
2. Run the cheapest proving form: `--version`, `--help`, or a dry run.
3. For `test_one`, run it against one real existing test file.
4. Exit 0 → write the command and a `commands_verified` entry. Anything else →
   `null` + append the key to `unknown[]`.

Do not run `setup`, `build`, or a full `test_all` just to verify — resolving the
executable is enough to establish availability for those. Record proof `resolve`
and the exact command used; never report their operation as executed successfully.

> This recipe exists because of a real failure: a repo's agent doc documented a
> binstub that did not exist in the repo, and every plan that cited it was wrong.

## 5 — Tests

- **Framework**: from the dependency plus the CI invocation. rspec, minitest,
  jest, vitest, pytest, unittest, go test, cargo test, phpunit, exunit, junit,
  xunit.
- **Location**: mirrored (`spec/`, `test/`, `tests/` shadowing the source tree) or
  colocated (`*.test.ts` beside its source). Decide by counting real files, not
  by convention lore.
- **Naming**: the actual pattern — `*_spec.rb`, `*_test.go`, `test_*.py`,
  `*.test.tsx`.
- **Kinds**: the real subdirectories or tags that partition the suite (`model`,
  `service`, `controller`, `system`, `component`, `integration`, `e2e`, `unit`).
  Only kinds with at least one real file.
- **Coverage gate**: a tool that can fail CI on coverage —
  simplecov+undercover, `--coverage` thresholds, codecov with a required status.
  Record the command, and whether it gates the merge.

## 6 — Layers

No fixed vocabulary. Derive them:

1. List directories under each `paths.src` root, depth 1–2.
2. Keep a directory with **≥2 files** and a name that reads as a role
   (`models`, `services`, `controllers`, `components`, `jobs`, `handlers`,
   `repositories`, `usecases`, `views`, `hooks`, `stores`, `middleware`, …).
3. For each kept directory pick **one exemplar**: the file closest to the median
   size, so it shows the shape rather than the extreme.
4. Map the layer to a test kind from recipe 5 when one matches.
5. No directory qualifies → `layers: []`. `code-plan` falls back to per-file
   discovery. That is a valid outcome, not a failure.

Then write `<paths.rules>/<layer>.md` from `assets/layer-rule-template.md`, stating
only what the exemplar demonstrates. A layer keyed `design` gets
`rules/design-layer.md` instead: `rules/design.md` is the design contract's.

## 7 — Tracker adapter

`--tracker <adapter>` in the request settles this outright: write it, skip the
table, skip the question.

| Evidence | Adapter |
| --- | --- |
| Linear MCP tools available in session, or `[A-Z]{2,5}-\d+` in recent branch names | `linear` |
| Plane MCP tools (`mcp__plane__*`) available in session, or an `app.plane.so` URL in the repo | `plane` |
| `.github/ISSUE_TEMPLATE/`, `gh` present, issues referenced as `#\d+` in commits | `github-issues` |
| Jira MCP, or `[A-Z]+-\d+` with a Jira URL in the repo | `jira` |
| Shortcut MCP, or `sc-\d+` in recent branch names, or an `app.shortcut.com` URL in the repo | `shortcut` |
| None of the above | `none` |

**A connected MCP outranks a pattern.** `[A-Z]{2,5}-\d+` and `[A-Z]+-\d+` match the
same branch names — `ENG-412` is a valid Linear id, Jira key and Plane identifier —
so the regex alone never decides between them. One tracker's MCP connected and not the
other's is decisive. Both connected, or neither, and the patterns tie: that is a real
ambiguity, not a coin to flip.

Then, by outcome:

| Outcome | Action |
| --- | --- |
| Exactly one row matches | Write it. No question |
| Two or more rows match, and no connected MCP breaks the tie | `"unknown"` → **ask** |
| No row matches, no tracker MCP is connected, and recipe 2 matched a manifest | `none`. No question — this repo has no tracker, which is a valid configuration |
| No row matches, no tracker MCP is connected, and recipe 2 matched no manifest | **ask**. A repo with no product code yet has no branches, commits or templates for the patterns to read; their silence is not evidence |
| No row matches, but a tracker MCP **is** connected | `"unknown"` → **ask**. The session has a tracker the patterns did not see |

The question, when it happens: state what was found and what it was ambiguous
between, list the candidates plus `none`, and let the user pick. Ask once. In a
repo with no product code the candidates are the five adapters plus `none`, and
an explicit `none` is the answer, not an ambiguity: write it with no `unknown[]`
entry.

Declined, or "none of these" → write `none`, append `tracker.adapter` to `unknown[]`,
and say in the report that the adapter is undetermined rather than absent. **Never
persist `"unknown"` in `tracker.adapter`** — the consumers read that key as an enum,
and `unknown[]` is where the uncertainty is recorded.

Then record `issue_pattern` and whether the adapter can supply a branch name
(`branch_from_tracker`). `linear` and `shortcut` supply one; `jira`, `plane` and
`github-issues` do not.

Why this is asked rather than guessed: a wrong adapter yields the wrong branch name
and the wrong issue reference in the PR, and `none` is also the legitimate answer
for a repo with no tracker at all. One question is cheaper than either failure.

## 7b — Tracker create target

Only when recipe 7 landed on something other than `none`, **and** that adapter's
mechanism is reachable in this session (see
`../../code-handoff/references/tracker-adapters.md` for which mechanism each one uses).
Not reachable → write `create.supported: false` and move on. Ask nothing: a
question about a tracker nobody can reach wastes the user's turn.

Reachable → enumerate, then fill the target:

| Adapter | Enumerate | Required target |
| --- | --- | --- |
| `linear` | teams | `create.team` |
| `shortcut` | groups / workflows | `create.team` |
| `jira` | projects | `create.project` |
| `plane` | projects of the MCP's workspace (`project list`) | `workspace` (`workspace retrieve` → `slug`) and `create.project` (the identifier, e.g. `LAW`) |
| `github-issues` | Projects linked to the repo — see below | neither; `create.project` optional |

- Exactly one result → write it. No question.
- More than one → **ask once**, listing them. This and the § 7 adapter question are
  both conditional; a repo with an obvious tracker and a single team is asked
  neither.
- The user declines to choose → `"unknown"`, appended to `unknown[]`, and
  `create.supported: false`. `task-create` then writes drafts and says why it stopped
  there.

Then, with the target known:

- `create.initial_state` — the target's first unstarted state, by name. None
  identifiable → `null`. `plane`: the project's default state (`default: true`,
  usually `Backlog`) — never `Ready to Develop`, which only a human sets.
- `create.default_labels` — `[]` unless the repo's existing issues show a label
  applied to effectively all of them. Never invent a scheme.
- `create.epic_kind` — from the adapter: `parent-issue` (`linear`), `epic`
  (`shortcut`), the project's Epic issue type (`jira`), `parent-issue` (`plane`), `parent-issue` when
  native sub-issues are usable (`github-issues`), otherwise explicit `task-list`
  fallback. Provider support and connected relation capability are separate checks. The adapter's `### Create` section owns the detail.
- `create.supported` — `true` only when the mechanism was reachable **and** every
  required target for that adapter is a real value.
- `create.fields` — where a draft's `Priority` and `Size` are written. Recipe 7c.

`github-issues` projects: a Project is optional, but it is the only place a GitHub
issue can carry a priority or a size. List the ones linked to the repo:

```bash
gh api graphql --paginate -F owner=<owner> -F name=<repo> -f query='
  query($owner: String!, $name: String!, $endCursor: String) {
    repository(owner: $owner, name: $name) {
      projectsV2(first: 50, after: $endCursor) {
        nodes {
          number title closed
          owner { ... on User { login } ... on Organization { login } }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }'
```

`--paginate` walks every page; decide only on the full list, never on the first
page. Open ones only. Exactly one → `create.project` is `<owner-login>/<number>`,
with the **Project's** owner — a user Project can be linked to an organization repo,
and Project numbers are only unique per owner. Several → ask once, listing
`<title> (<owner-login>/<number>)`, with "none" as an option. None → `null`. A token without the `read:project` scope
fails the call: `create.project` and both `create.fields` keys become `"unknown"`,
appended to `unknown[]`, and the report names `gh auth refresh -s project` as the
fix — the same scope `code-handoff` needs to write the fields later.

## 7c — Priority and size fields

Only when 7b left `create.supported: true`. Otherwise both keys are `null` for
adapter `none` and `"unknown"` for the rest — never guess a field nobody looked at.

Enumerate the target's fields and match by name, case-insensitive. Write the name
**as the tracker spells it**; `code-handoff` matches it again at create time.

| Adapter | `fields.priority` | `fields.size` |
| --- | --- | --- |
| `linear` | `priority` — always native | `estimate` when the team's estimate scale is T-shirt; another scale or estimates off → `null` |
| `github-issues` | the `create.project`'s single-select field named `Priority` (`gh project field-list <n> --owner <owner> --format json`); no project or no such field → `null` | same, field named `Size` |
| `jira` | `priority` when the project's create metadata offers it; else `null` | a field named `Size` or `T-Shirt Size` in the create metadata; else `null` |
| `plane` | `priority` — always native | `estimate` when the project's estimate has `XS`–`XL` points; no estimate or another scale → `null` |
| `shortcut` | the `Priority` custom field when the workspace has it enabled; else `null` | a custom field named `Size`; else `null`. Story points never count |

Then check the options. A field whose options cannot carry the scale — a
`Priority` with only two options, a `Size` without `XS`–`XL` — is still written,
and the report names the values that will not map. `code-handoff` already leaves an
unmatched option unset and says so; `init` only says it first.

A field under another name — `Prioridad`, `Estimate` as a T-shirt select — is not
matched automatically. It surfaces as `null`, and the report says to set the name
by hand in `config.json`. Sync keeps a hand-set name that still exists in the
tracker; one that no longer does is reported and asked, like a hand-edited file.

## 8 — Graph

Two independent checks, both required for `graph` to be non-null:

```bash
command -v graphify
test -f graphify-out/graph.json
```

CLI + graph → fill `graph` with

```json
{
  "tool": "graphify",
  "out": "graphify-out",
  "query": "graphify query \"{q}\"",
  "path": "graphify path \"{a}\" \"{b}\"",
  "explain": "graphify explain \"{node}\"",
  "update": "graphify update ."
}
```

Query/explain/path are read-only; update is reserved for init's first build, sync,
or explicit graph maintenance. `graph.update` above refreshes code structure only; semantic doc
changes require the Graphify skill's incremental `--update` flow, as specified
in `../../sync/references/reconciliation.md`. Do not treat CLI success as proof
that documentation in the graph is current. `graphify` has flags beyond these (`--dfs`, `--budget`,
rebuild modes); they do not go in the config — `code-plan` needs the three read
commands, not the tool's whole surface.
CLI only → `init` builds the code graph with `graphify update .` (SKILL.md § Graph),
then fills `graph`. That build is code-only: no LLM, no tokens. A semantic build
(`graphify .`) is never run here.
Neither → `graph: null`; report source-only discovery honestly.

Before building, check whether the graph output is excluded (`git check-ignore -q
graphify-out`, true whether the rule lives in `.gitignore` or `.git/info/exclude`).
If it is, set `worktree.share_graph: true` — a fresh worktree will have no graph
of its own.
Uncovered → `graphify-out/` is a local build artifact, never a team contract;
append it to `.git/info/exclude` (never `.gitignore` — same reasoning as ticket
drafts), then set `worktree.share_graph: true`.

## 9 — Branch and commit conventions

```bash
git log --format=%s -50
git for-each-ref --format='%(refname:short)' refs/remotes/origin --count=30
```

Conventional Commits (`feat:`, `fix:`, `chore(scope):`) in a clear majority →
record it. Branch prefixes (`feature/`, `fix/`, `<user>/<issue>-<slug>`) →
record the dominant shape. A 50/50 split is not a convention: write `unknown`.

## 10 — Agent docs

Find `CLAUDE.md`, `AGENTS.md`, `.cursor/rules/*`, `.windsurf/rules/*`,
`.github/copilot-instructions.md`, `.clinerules/*`, `.kiro/steering/*`, plus every
local markdown file they link to, one level deep. List them in `docs.agent_docs`.

Resolve symlinks: two paths pointing at one file are one doc, and loading both is
loading the same file twice. This is also why `CLAUDE.md` is symlinked to
`AGENTS.md` rather than copied when both are absent.

Ignore any `<!-- shipit:contract -->` or `<!-- shipit:design -->` block you find:
shipit wrote it on a previous run. It is a pointer, not a source. A doc containing
nothing else is not an agent doc and does not go into `docs.agent_docs`.

Then add the headings of `docs/**/*.md`, `.shipit/docs/**/*.md` and `README.md` to
the inventory, and
**subtract**. Anything those docs already state is linked, not written again. What
remains is what shipit records. A doc contradicting the repo is asked about, per
SKILL.md § Existing documentation.

## 11 — Companions

Report-only. See `skills/doctor/references/tiers.md` for the tier definitions and
the exact commands. Fill `companions` with `present` / `absent` per entry.

Context7 is not recorded here: it is a session fact `doctor` reports. Framework
rows in `stack.md` carry the installed version from the lockfile, which is what
`references/docs-lookup.md` queries against.

## 12 — Worktree defaults (first init only)

- `enabled: false`. **Always false at init.** Worktrees are opt-in: the founder
  flips it when they actually want parallel tasks, once `worktree.setup` and the
  repo's local config are known to survive a fresh checkout. Defaulting to true
  buys friction on every first plan for a feature most repos never need.
- `root: "../worktrees/<repo-name>"`, repo name from the toplevel basename.
- `base`: the default branch from recipe 1.
- `link: []` — **empty at init** except the Rails credentials keys the user accepts
  below. Only the user adds other paths here, knowing
  it symlinks untracked files (often secrets) into every worktree. `.env*` files
  need no entry: `run` copies ignored ones into its worktree itself.
- `share_graph`: from recipe 8.
- `setup`: `commands.setup` if it verified green, in its non-serving form (a Rails
  `bin/setup` that ends in `bin/dev` → `bin/setup --skip-server`). Otherwise the
  frozen install of each lockfile from recipe 2, joined with `&&`: `npm ci`,
  `pnpm install --frozen-lockfile`, `yarn install --immutable` (Berry) or
  `--frozen-lockfile` (classic), `bun install --frozen-lockfile`, `bundle install`,
  `uv sync --frozen`, `poetry install`, `composer install`, `mix deps.get`.
  An install must never rewrite a lockfile. No lockfile → `null`. With
  `database: "per_worktree"`, a setup that is neither `bin/setup` nor runs
  `db:prepare` gets `&& bin/rails db:prepare` appended: it creates the worktree's databases.
- `credentials` and `database` — Rails only (`config/application.rb` plus `rails`
  in `Gemfile.lock`); otherwise `null`, nothing asked. Each is a decision: ask it
  once after detection, with its consequence; the recorded answer is never
  re-asked. `sync` asks the same when the key is absent.
  - `credentials`: a tracked `config/credentials.yml.enc` or
    `config/credentials/<env>.yml.enc` whose key (`config/master.key`,
    `config/credentials/<env>.key`) exists here and is ignored → "Link the Rails
    credentials key into every worktree? Without it, credentials read as nil
    there." Yes → `"link"` and append each key to `link[]`; no → `"skip"`. No
    such key → `null`.
  - `database`: `config/database.yml` with a `postgresql`, `mysql2` or `trilogy`
    adapter → "Give each worktree its own development and test databases?
    Shared, parallel test runs reload each other's schema and one card's
    migrations leak into another's `schema.rb`." Yes → `"per_worktree"`; no →
    `"shared"`. SQLite or no database → `null`. Nothing is edited here: `run`
    suffixes the names in each worktree's own copy and marks it `skip-worktree`,
    so the change never reaches a commit.

## 13 — App server for QA

`qa.serve` is the command that serves the app in the foreground on a port given
by `{port}`; `qa.url` is `http://localhost:{port}`. Only from evidence, first match:

- Rails (`config/application.rb`, `rails` in `Gemfile.lock`) → `bin/rails server -p {port}`.
- Django (`manage.py`) → `python manage.py runserver {port}`, through the repo's
  runner when recipe 2 found one (`uv run`, `poetry run`).
- `package.json` with `next` → `npx next dev -p {port}`; with `vite` →
  `npx vite --port {port} --strictPort`; through the package manager from recipe 2.
- Anything else, a command that daemonizes, or one that needs services the
  checkout does not start (a separate API, Docker) → `null` for both, and
  `qa.serve` goes in `unknown[]`. Never verify it by starting it at init.
