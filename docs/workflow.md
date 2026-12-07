# Workflow

How shipit takes an issue from ticket to pull request. Start with the [README](../README.md) for install and the command list.

## Diagrams

Three views of the flow. Each image is a preview; the `.html` next to it is the
interactive version (open it in a browser), and the `.workflow.json` is its source,
rendered with [archify](https://github.com/tt-a1i/archify).

**From idea to pull request**: every skill, in order ([interactive](diagrams/shipit-flow.html)).

![shipit: from idea to pull request](diagrams/shipit-flow.png)

**From story to ticket**: how a ticket stays tied to its product story ([interactive](diagrams/story-to-ticket.html)).

![shipit: from story to ticket](diagrams/story-to-ticket.png)

**`run`**: one ticket, five subagents ([interactive](diagrams/run-pipeline.html)).

![shipit run: one ticket, five agents](diagrams/run-pipeline.png)

## The cycle

For an existing issue/card, Claude Code and local Codex can run the whole cycle:

```
/shipit:run ENG-412
/shipit:run https://linear.app/team/issue/ENG-412/...
```

`run` fetches the task through your configured tracker, checks its acceptance
criteria, switches to `main`, fetches its remote and merges the upstream SHA with
`--ff-only --no-overwrite-ignore`, then creates the task branch. This protected
equivalent of `git pull --ff-only` also preserves ignored local files. Five sequential
native subagent stages then sync context, plan, implement/validate, sync context
again and deliver
under `handoff.allow`. When the committed sync baseline already matches the checkout
and every configured command still resolves, the first sync is settled by the stdlib
helper in seconds and no synchronizer subagent runs. The coordinator waits for each result; missing models,
blocked criteria or failed validation stop the pipeline. Pending user changes are
never stashed or discarded. Your repo must already have `.shipit/config.json`, Python
3.10+, a clean checkout and `main` tracking a remote `main`.

At the start of `code-plan`, the issue moves to `In Progress` or the tracker's equivalent
and is read back to verify success. This applies to standalone `/shipit:code-plan` and
the planner inside `run`, independently of `handoff.allow`. A missing status
mapping or tracker write access blocks planning. Plans without an issue, or with
adapter `none`, stay local. Issues already in progress, review or a terminal state
are never moved backwards; `run` resumes at later stages do not repeat the transition.

| Stage | Claude Code | Codex |
| --- | --- | --- |
| Sync (before and after) | Sonnet 5.5 / medium | Sol 6.1 / medium |
| Plan | Opus 5.5 / high | Astra 6 / high |
| Implement | Sonnet 5.5 / high | Sol 6.1 / high |
| Review | Opus 5.5 / high | Astra 6 / high |
| Handoff | Haiku 5.5 / medium | Luna 6 / medium |

These are pinned IDs, not moving aliases. Optional per-repo overrides live under
`run.models.<anthropic|openai>.<stage>` as complete `{model, effort}` pairs;
Claude overrides also need a matching native agent definition. Configs without
`run.models` use the defaults without an upgrade. An observed runtime substitution blocks the
stage; unavailable effective-model metadata is disclosed rather than guessed.

The explicit request to run the issue authorizes execution within its criteria,
after the coordinator checks the generated plan. Scope/security/data blockers
still go to the user. `code-implement --defer-handoff` lets the builder return control
before review, final sync and the separate delivery agent run. The reviewer runs
`code-review` read-only; must-fix findings return to the builder once, then to you.
After review, `run-qa` checks each acceptance criterion in a headless browser
(`qa`, one video each); a failed criterion also returns to the builder once, then
to you. With `qa.serve` set, `run` starts the app from the run's own checkout on a
free port for that check and stops it afterwards, so card worktrees are checked
too. Without it, or when the app does not answer, the check is skipped without
blocking delivery.
Standalone `code-implement` also returns its report; invoke `code-review`, `sync`
and `code-handoff` explicitly afterward.

State and issue/checkout locks live under the Git common directory, outside the
diff. Repeating an issue resumes its saved branch and checkpoints without pulling
main again or duplicating delivery. Give QA feedback in the same chat: failures
return to the builder on that branch. Ready for QA includes where to test, setup
and complete plain-language steps. Missing test environment is reported as QA
blocked; a PR or green tests never means human QA passed. One card runs in the
current checkout; `/shipit:run ENG-412 ENG-413` runs several at once, each in a
worktree `run` creates — see [Parallel `run` sessions](#parallel-run-sessions).

The individual cycle remains available:

```
/shipit:init        read the repo, write the contract   once per repo; safe to re-run
        │
/shipit:product-discovery  interview → PRD               once per product; re-run to update
        │
/shipit:product-mvp-cut    PRD → MVP cut                 re-run to add or reclassify stories
        │
/shipit:design-system  interview → design contract       once per repo with UI; re-run to update
        │
/shipit:task-create a need becomes a ticket, or an epic  when there is no ticket yet
/shipit:task-import a client's card becomes a ticket     when the card lives in the client's tracker
        │
/shipit:sync             reconcile context before planning
        │
/shipit:code-plan        plan contract in the current checkout once per task
        │
/shipit:code-implement   red/green + validation scoped to the change
        │
/shipit:code-review      ponytail-review + plan + repo rules   read-only verdict
        │
/shipit:sync             reconcile contracts/docs after implementation
        │
/shipit:code-handoff     branch, commit, push, PR body           delivery side effects
                    tracker + threads only if allowed
        │
/shipit:qa          criteria in a hidden browser, a video each   before you sign QA off
        │
/shipit:pr-fix      review comments + red CI             as needed
                    `--comments` / `--ci` to scope
```

Use `/shipit:task-next` to recommend the next executable issue from the live
configured tracker. Like a senior project manager, it first reads the whole board
(work in progress, review, blocked, active cycle, epics in flight), flags owned work
to finish before starting, and follows the dependency path from the most urgent
outcome to its first ready step. It weighs Goal/project relevance, priority, cycle
commitment, explicit order and verified dependencies, then explains its choice,
alternatives and blockers. It is read-only and never marks work started. `code-plan` repeats the Goal and
prerequisite checks before its startup status transition.

Plus three for visibility:

```
/shipit:doctor      do I have everything, and what does each gap cost
/shipit:status      every in-flight worktree, its PR, its tracker state
/shipit:retro       after a run: environment fixes as exact patches, on your yes
```

## Maintaining repository context

`init` sets a repo up in any state — new, documented, legacy `.sdd/`, or already
initialized. Re-running it reconciles through sync's merge and reuses every
recorded answer. Use `/shipit:sync` in the routine cycle to migrate configuration
and reconcile affected stack, commands, conventions, layers, rules and
documentation. `/shipit:sync --check` inspects without writing;
`--upgrade` migrates config only and does not certify repository context freshness.
The old `init --upgrade` invocation redirects without modifying files.

Sync preserves preferences, human edits, explicit permissions and design decisions.
Generated facts update from evidence; human-doc corrections need the request/plan's
authorization, and conflicts remain visible. `.shipit/sync-state.json` stores accepted
contract bases, the baseline commit and hashes of uncommitted sources, and is committed with the contract; dates never
decide whether an edit is human. Legacy contracts without that baseline are reconciled
conservatively. No-change sync does not rewrite files. Python 3.10+ is needed for
the baseline helper. Graph queries guide discovery; existing graphs receive local
incremental maintenance only in their owning checkout. Code structure uses
`graphify update .`; documentation and other semantic inputs use the available
Graphify skill's `/graphify <repo> --update` flow, including deletion handling.
Structural and semantic coverage are reported separately; missing capabilities
leave explicit stale/unknown coverage. This applies to standalone sync and both
run checkpoints. `--check` and `--upgrade` do not update the graph. No automatic
tool installation or full graph build.

Run checkpoints are `sync_before → plan → implement → review → qa_check → sync_after → handoff`.
Both sync checkpoints use the independently configurable `run.models.<provider>.sync`
route. The final sync produces a separate delivery report including contract/doc
edits and final validation; the builder report remains immutable. A newly required
failed check returns to implementation and then sync. Active runs saved before
sync checkpoints require explicit reconciliation/replanning on their saved branch;
already delivered effects and journals must be reconciled before retrying.

## From a need to a ticket

`/shipit:task-create` is the entry of the cycle, for when the work exists as a sentence in
Slack and nowhere else. It drafts the ticket against your repo — grounded in real
paths, not invented ones — shows it to you, and creates it only after you say yes.

Like a senior project manager, it first surveys the board: it searches the tracker,
local drafts and `backlog.md` for work that already covers the need. A duplicate or
overlap stops the draft until you choose — use the existing ticket, narrow this one
to the remainder, or create it anyway with the difference stated. The draft's
**Related work** places it on the board: the outcome it advances, its parent epic
and neighbouring tickets, with priority set against what the board is driving.

```
/shipit:task-create "sessions should expire after 30 idle minutes"
```

One coherent outcome stays one ticket even when it spans several layers. Multiple
separately useful outcomes may become an **epic with children**, each complete and
understandable on its own. `--epic` and `--single` override the shape subject to
coherent scope; `--dry-run` stops at the draft. `--plan` plans one executable task:
for published work it uses `task-next` scoped to the created IDs; for local drafts
it checks the same readiness policy. It never chooses the first child blindly.

Every task carries **Problem**, **Goal**, **What to do**, explicit exclusions when
needed, observable acceptance criteria and **QA / validation scenarios**. Each
scenario states preconditions, action, expected result and the criteria it proves.
UI checks are plain language; internal work uses measurable system evidence.
Children have their own complete descriptions, with a compact parent index.
Concise is the default, with enough detail to preserve scope and reproducibility;
there is no fixed line count or five-scenario cap.

Type (**Bug**, **Feature**, **Chore**), **Priority** (`P0`–`P3`, default `P2`) and
**Size** (`XS`–`XL`, scope and uncertainty, never hours) are required for every
issue. Only epic parents are `XL`; `--priority` and `--size` set parent values.
`init` detects existing native field mappings in `tracker.create.fields`.
Unmapped values remain in the issue body and are reported; shipit never invents
fields or converts T-shirt sizes into story points.

A **dependency** names the required output and observable unblock condition. Such
work can be fully defined and published while blocked. **Suggested order** is a
preference; **parent-child hierarchy** groups work. Neither automatically blocks a
child. Essential missing scope, permission, monetary, data or external-contract
behaviour needs a decision before publishing or planning; shipit does not invent
business rules to complete the template.

By default the draft is the deliverable. With `issue_create` in `handoff.allow`,
`task-handoff` publishes the reviewed draft after authorization. It uses the configured
provider's available capabilities for parent and blocking relations. Unsupported
relations stay explicit in issue prose and are reported as requiring manual
linking; a text reference is never claimed as a native relation.

### From a client's card

When the work already exists as a card in the client's tracker,
`/shipit:task-import <card url> [<card url> …]` reads it — Jira, Shortcut or
GitHub Issues — and runs `task-create` with the card as the request. Several URLs
are drafted one by one, then duplicates, open questions and the authorization to
publish are asked in a single round. Attachments are linked under `Problem`, not
copied. The ticket keeps its structure,
and the sentences inside are written the way a teammate would explain the work:
everyday words, the person affected, the client's own names for things. The board
survey finds a card imported before, what the client left out is asked rather
than invented, and publishing is the same authorized `task-handoff`, into
the project of the `import` block when the repo's own tracker is not the team's
(`/shipit:sync --import-tracker linear`), else `tracker.create.project`. The
client's tracker is never written to, and an import without that project stops
at the draft.

The draft lands at `.shipit/tasks/<slug>.md` and is excluded from git — once the issue
exists, the tracker is the source of truth, and a stale copy
in the repo is worse than none. Re-running the delivery on a draft that already
carries ids creates nothing: the `Created` block is the idempotency ledger, which is
what makes a half-finished epic safe to retry.

### Trackers

| Adapter | Reached through | An epic is | Bug/Feature/Chore maps to | Priority / Size map to |
| --- | --- | --- | --- | --- |
| `linear` | Linear MCP | a parent issue with sub-issues | an existing team label | priority / T-shirt estimate |
| `jira` | Jira MCP | the project's `Epic` type, enumerated first | the issue type | priority / a `Size` field if any |
| `shortcut` | Shortcut MCP | a native Epic | the story type, exactly | `Priority` / `Size` custom fields if any |
| `github-issues` | `gh` | native sub-issues when supported; explicit text index otherwise | a supported native type or existing repo label | the Project's `Priority` / `Size` fields |
| `none` | — | — the draft is the deliverable | — | — |

`init` detects which one you use, and asks only when it genuinely cannot tell —
`ENG-412` is a valid Linear id *and* a valid Jira key, so a branch name alone never
decides between those two; a connected MCP does. A clean match asks nothing, and a
repo with no tracker at all is not a question either — unless it has no code yet:
with nothing to detect from, `init` asks once. `/shipit:sync --tracker linear`
sets it outright, for CI or to correct a bad detection without hand-editing JSON.

An ambiguity nobody resolves is recorded as `none` **and** listed in `unknown[]`, so
it reads as undetermined rather than absent — the distinction that decides whether
`/shipit:task-create` failing to create anything is expected or a misdetection.

With the adapter settled and its MCP connected, `init` also picks up which team or
project new issues belong to, asking only when there is more than one. Unreachable
tracker → `create.supported` goes `false`, `task-create` still writes the draft, and
`doctor` says what is missing. States, labels, transitions and
issue types are always enumerated from your workspace and matched by name; an id
copied from someone else's workspace writes to the wrong place, silently.

`task-create`, `task-import`, `task-next`, `code-plan`, `code-implement`, and `pr-fix` never run `git commit`, `git push`, or a
PR command. Only `code-handoff` does — and what `code-handoff` may do is a config list, not a
judgement call:

```json
"handoff": { "allow": ["branch", "commit", "push", "pr_body", "pr_ready", "tracker_status"] }
```

That is the default `/shipit:init` writes. `code-handoff` creates a ready-for-review
PR, converts an existing draft when needed, and moves the linked card to
`In Review` after verifying PR readiness. It verifies the card update and preserves
review/QA/terminal states. No card or adapter `none` → the tracker step is `n/a`.
Tracker comments, review-thread replies and issue creation remain opt-in: add
`tracker_comment`, `thread_replies` or `issue_create` per repo. Existing explicit
allow-lists are preserved by sync and migrations. A capability that is not listed is not performed, and the run says
`skipped (not in handoff.allow)` rather than doing it anyway.
The `code-plan` startup transition to `In Progress` is separate and applies whenever
planning an existing issue with a configured tracker, including inside `run`.

The tracker reference is read only for enabled capabilities: status rules by
default, and comment/creation sections only when opted in.

PR descriptions lead with the problem and resulting behavior, then final
validation. Review notes cover concrete decisions, risks or deployment ordering
only when relevant. Aim for 100–180 visible words for ordinary changes, fewer for
trivial ones; material risks and pending checks stay visible even when longer.
QA steps sit visible in their own `## QA steps` section, as a checklist the tester
ticks off; supporting evidence stays in a details block. `code-implement` drafts the body, `sync` reconciles it with final
evidence, and `code-handoff` checks it before delivery and publishes it verbatim.

## Several repos — workspace

When one need spans repos that live side by side in a parent folder
(`acme/backend`, `acme/frontend`, `acme/infra`), run shipit from
the parent. `/shipit:init` there detects the child repos and hands over to
`/shipit:workspace`, which initializes each one in turn.

```
/shipit:workspace plan "customers book a slot from the web app"
/shipit:workspace run book-a-slot
/shipit:workspace            # the board
```

- **Plan.** The hub settles the contract between repos (routes, payloads, error codes,
  env vars) with you, orders the work and writes `.shipit-workspace/features/<slug>.json`.
  It accepts one cross-repo ticket, several existing tickets or free text.
- **Tickets just in time.** Only tasks with nothing upstream are created at first. A
  downstream ticket is written when its gate opens (default: the upstream PR is open
  and reviewed), from what the upstream repo really delivered.
- **Isolation.** Each child ticket is self-contained: the other side is "the API in
  `API_BASE_URL`", never a repo name, path or issue key. A lint checks it before the
  ticket is created.
- **Run.** The hub drives the normal `run` per child with `--repo <child>`, in the main
  session, one child at a time. A child with tracker `none`, and OpenCode, use the skill
  chain by hand. At merge, contract drift against the outcome proposes a patch to the
  downstream ticket.
- **Resume.** State lives in the feature file and each child's own run state.

Single-repo behavior is unchanged.

## Parallel worktrees — opt-in

**Off by default.** `code-plan` writes into your current checkout, like every other tool.
A fresh worktree does not inherit untracked local config — `.env`, credentials,
build caches — so enabling it before you know what your repo needs to boot from a
clean checkout buys friction, not parallelism.

Turn it on in `.shipit/config.json` when you actually want several tasks in flight:

```json
"worktree": { "enabled": true, "setup": "<the command that makes a clean checkout runnable>" }
```

Per-invocation override, no config edit needed — a flag in the request wins either
way: `/shipit:code-plan --worktree <request>` forces one, `--no-worktree` forces none.

Then `/shipit:code-plan` creates a worktree per task at `../worktrees/<repo>/<slug>` and
writes the plan inside it. Three things make that safe:

- **Collision detection.** Before finalizing its file list, `code-plan` reads the `Files`
  table of every active worktree's plan and intersects paths. Overlap is reported with
  the worktree that claims it, and the decision — sequence, narrow, or proceed — is
  recorded in the plan.
- **Shared graph.** Graph output is usually excluded via `.git/info/exclude`, so a fresh worktree has none.
  It is symlinked read-only from the main checkout. Graph updates happen only in the
  main checkout, after the merge.
- **Secrets stay local.** `run` copies ignored `.env*` files into its worktree and
  never overwrites one already there. `worktree.link[]` starts empty; anything else
  you list, such as `config/master.key`, is symlinked; for Rails, `init` asks once
  whether to add the credentials keys. A Rails credentials key missing from the
  worktree is reported. A copy or link the worktree would not ignore is removed and
  reported, so it never reaches a commit.

`/shipit:status` shows the board. `--prune` removes worktrees whose PR is merged,
never one that is dirty or still open.

### Parallel `run` sessions

Give `run` several cards and it creates one worktree per card under
`worktree.root` and runs their pipelines at once from the same session. One card
runs in your current checkout, as always:

```
/shipit:run ENG-412 ENG-413   # ../worktrees/<repo>/eng-412 and eng-413, in parallel
/shipit:run ENG-414           # the current checkout, no worktree
```

A session you open yourself inside a linked worktree is prepared the same way. The
same command again reuses the worktrees. Run metrics are counted per card worktree;
the coordinator's own tokens are shared evenly between the cards it runs.

- **`main` is left alone.** The task branch starts from the fetched upstream tip; the
  main checkout is never switched or required to be clean.
- **The worktree boots.** `run` copies the ignored `.env*` files and links, then runs
  `worktree.setup` once per new task, retried until the first checkpoint. `init` detects it from `commands.setup` or the
  lockfiles (`npm ci`, `bundle install`, `uv sync --frozen`…); an install never
  rewrites a lockfile. A Rails `bin/setup` runs as `bin/setup --skip-server`.
- **One database per worktree.** Copied `.env` files point every worktree at the same
  database: parallel test runs reload each other's schema and deadlock, and a shared
  development database leaks one card's migrations into another card's
  `schema.rb`. SQLite files inside the project are already separate. For Rails with
  Postgres or MySQL, `init` (or `sync` on an existing repo) asks once; on yes
  (`worktree.database: "per_worktree"`) `run` suffixes the development and test names
  in each worktree's own `config/database.yml` (`myapp_development` →
  `myapp_development_eng_412`) and marks it `skip-worktree`. Git then hides the edit
  from status, diff and `git add`, so it never reaches a commit, and the main
  checkout keeps its names. `setup` runs `db:prepare` to create them. A card that
  must change `database.yml` is told to lift `skip-worktree` first; an edit git
  cannot see blocks the run instead of being lost.
  Redis or search indexes need a per-worktree database number or prefix too.
  `--prune` does not drop these databases; run `db:drop` before removing a worktree.
- **No baseline conflicts.** `sync` inside a worktree defers `.shipit/sync-state.json`;
  run `/shipit:sync` on main now and then to record what merged.
- **When another card merges first.** Run the same card again. If its PR conflicts
  with main, `run` merges main into the branch, the builder resolves and revalidates
  within the card, and delivery pushes the merge to the same PR. A conflict that
  changes the card's scope comes back to you. Never a rebase or force-push.
- **Resume from the same worktree.** Another session can read the run's status but
  continues it only from its own worktree.
