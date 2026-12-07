---
name: workspace
description: Use when one parent folder holds several git repos (`backend/`, `frontend/`, `infra/`) and one need spans them. Initializes every child, plans the need into one repo-local ticket per repo, runs shipit's normal `run` in each child in dependency order, and reports a board. Children never learn about each other. Do not use inside a single git repo, and do not use to write product code.
metadata:
  input: workspace-request
  output: workspace-board
  writes_product_code: false
---

# shipit workspace

A hub-and-spoke coordinator for a folder that is not a git repo and holds several that
are. The hub sits in the parent; each child keeps its own `.shipit/` contract, tracker,
plans and PRs, and runs shipit's normal per-repo workflow unchanged.

The hub does three things no child can: it holds the cross-repo contract, it orders the
work, and it **translates** what one repo delivered into a self-contained requirement for
the next. A child never sees the workspace.

## Required

- Required: `<parent>/.shipit-workspace/workspace.json` (absent → `init` below).
- `references/translation.md` before writing or linting any child ticket.
- Per child, only what the plan needs: `.shipit/stack.md`, `.shipit/conventions.md`,
  `.shipit/config.json` (`tracker`, `language`, `commands`) and the files named in the
  manifest's `contracts`. Never a child's code beyond them.
- `<parent>/.shipit-workspace/product/{prd,mvp}.md` when present. Only the hub reads them.
- `scripts/workspace_state.py` owns every write to `.shipit-workspace/`. Python 3.10+.
  Below, `ws` is `python3 <plugin>/skills/workspace/scripts/workspace_state.py` and
  `--root` is the parent folder's absolute path (the session's cwd).

## Hard rules

- **Per-repo behavior never changes.** Inside a child, `init`, `run`, `task-create` and
  the rest behave exactly as in a lone repo. Everything here is additive.
- **Strict isolation.** A child ticket, plan, PR body and comment never names a sibling
  repo, a sibling path (`../x`), a sibling origin slug, a sibling issue key or the parent
  ticket. The other side is named by role: "the API configured in `API_BASE_URL`".
- **The hub is the only writer of `.shipit-workspace/`.** No child skill is told it exists.
- **The hub runs in the main session.** `run-*` agents cannot spawn agents, so the hub
  follows `../run/SKILL.md` itself per child with `--repo <child>`; it never nests a `run`.
- **Evidence stays in the hub.** An outcome's `evidence` (diffs, SHAs, PR links) is never
  copied into a child ticket.
- **Never lower a gate.** A downstream ticket is created, and a downstream `run` started,
  only once `workspace_state.py next` says so.
- **Decisions are asked.** Mapping tickets to repos, the split, a description patch and a
  comment on the parent ticket each need the user's yes. Nothing is applied on a guess.
- **Prose language.** The hub's chat follows `language.plan` in `workspace.json`; child
  tickets follow that child's `language.task`.
- **Per-child failures stay per child.** A child that fails is reported and its dependents
  wait; unrelated children continue.
- No product code, commit, push or PR from the hub itself; those stay in each child's
  `run` or `code-handoff`, under that child's `handoff.allow`.

## Modes

`/shipit:workspace init | plan <need> | run <slug> | status`. Bare `/shipit:workspace`
is `status`. Run `ws detect --root <parent>` first: not a
workspace parent and no manifest → say so and stop; inside a git repo, point to the
per-repo skills.

### init

Reached from `/shipit:init` in a non-git folder (it passes `--language` and `--tracker`
through), or directly.

1. `ws detect --root <parent>` → at least two immediate child git repos. `worktrees/`, hidden
   folders and linked worktrees are ignored. Fewer → stop as `init` does today.
2. Ask once for what is shared: the output languages and whether to install graphify
   (`../init/SKILL.md § Graph`, once for the machine). Skip what a flag already answered.
3. Per child, in sequence, in this session (`init` is interactive): run `../init/SKILL.md`
   with `--root <child>` and the shared answers. `--tracker` is forwarded only when the
   user gave it explicitly, and then applies to every child; otherwise each child detects. It asks its own per-repo questions
   (tracker if ambiguous, ticket target, migrations). A child that fails is reported
   and does not stop the others.
4. Show a per-repo report: contract written, tracker, `unknown[]`, failures. Ask which
   repos expose a contract file (`openapi.yaml`, a schema) and which consume another.
5. On confirmation, `ws init --root <parent> --language … --contracts name=file
   --consumes name=repo`. `--language` here is only the resolved `plan` and `task` (a
   tag, or `plan=es,task=en`); child init keeps the full flag, `pr` and `code` included.
   It writes `workspace.json` only with at least two children that
   have a valid `.shipit/config.json`, and lists the rest as skipped.
6. Next: `/shipit:workspace plan`, or `/shipit:product-discovery` here for a workspace PRD.

### plan

Input is one of three shapes; the mode is recorded in the feature's `source.mode`.

| Input | `source.mode` | What the hub does |
| --- | --- | --- |
| One cross-repo ticket | `split` | Splits it into one task per repo and records the ticket as `source.issue` |
| N existing tickets | `tickets` | Maps each to a repo, infers order, asks confirmation |
| Free text need | `need` | Interviews as `task-create` does, then splits as `split` |

1. Read the manifest, the workspace PRD (relevant stories only) and each involved child's
   context per the budget. Read the live ticket(s) through the owning tracker when given.
2. Settle the **contract**: for every seam between repos, the full spec — method, route,
   payload, error codes, auth, env vars. Unresolved essential decisions go to the user;
   never guessed. This is the hub's own record and is stored as `contract`.
   Also record the confirmed need as feature `need` (`need` mode) and each task's own
   scope and acceptance criteria as its `requirement`, interface or not (a UI
   interaction, a copy rule). Hub-only, never copied into a child ticket as is.
3. Build the task list: `id`, `repo`, `depends_on`, `gate`. The provider of a seam comes
   before its consumer; default `gate` is `qa` (the upstream PR is open and reviewed);
   `done` means upstream human QA passed (`run`'s `done` stage).
   Infrastructure that others deploy onto comes first. Independent tasks share a wave.
4. **`tickets` mode.** Map each ticket to a child by issue key (`github-issues:owner/repo`)
   against each child's `tracker`, or by its tracker project; one that matches none, or
   several, is asked. Order comes from what each ticket provides and consumes. Draft the
   plan JSON, then lint each description with `ws lint --plan-file <plan.json>` so the
   other tickets' keys, and the parent's, are already blocked before the feature exists.
   In the plan, `issue` is the canonical key (see *Creating a child ticket* step 4) and
   `issue_id` the human id; `feature create` rejects any other `issue`. A parent ticket's
   human id goes in `source.issue_id`.
   With a block or an outcome that is new from upstream, propose a description patch and
   apply it only on yes.
5. Show the split, the order and the contract. On confirmation, write the feature:
   `workspace_state.py feature create --slug <slug> --file <json>`.
6. **Just-in-time tickets.** Create now only the tasks with no unmet dependency. A
   downstream ticket is written when its gate opens, from its stored `requirement` and
   the feature `need` (in `split` mode the parent ticket plays `need`) plus the real upstream outcome, never from the plan's prediction.
7. A parent ticket that lives in a child's tracker is labelled `shipit:workspace` (with
   the user's yes) so that child's `task-next` reports it as coordinated by a workspace.

#### Working in a child

`task-create`, `task-handoff`, `code-plan`, `code-implement`, `code-review` and
`code-handoff` have no root flag and read `.shipit/config.json` and call `git` from the
working directory. The hub never changes them; it runs each one with the child as its
working root:

- Prefix every shell step with `cd <child-abs-path> &&` (the shell resets between calls),
  or use `git -C <child>`; `gh` with `-R <owner/repo>` of that child's own origin.
- Read the child's `.shipit/*` by absolute path, and name that path as the repo root in
  every instruction and delegation.
- Never run one of these from the parent: it has no `.shipit/` and is not a git repo.

#### Creating a child ticket

For a task whose turn has come, in the child's own context:

1. Translate per `references/translation.md` into a repo-local requirement.
2. Write it to a scratch file outside every repo and run `ws lint --root <parent> --repo
   <child> --file <draft>`. A block is fixed and re-linted; a warning is read, not obeyed.
3. Run `../task-create/SKILL.md --dry-run` as in *Working in a child*: it writes the draft
   in the child's `<paths.tasks>`, its `language.task`, and stops before `task-handoff`.
   Lint that file (`ws lint --root <parent> --repo <child> --file <child>/<paths.tasks>/<draft>`)
   and fix a block there. Only when lint passes, show the linted final draft and obtain
   the user's explicit approval for it (an earlier explicit authorization counts only if
   it covers exactly this draft: `--dry-run` skipped `task-create`'s own question, and
   `task-handoff` never asks). Then run `../task-handoff/SKILL.md` if that child allows
   `issue_create`; otherwise the user publishes the draft.
4. Record the result: `ws feature set-draft`, or `ws feature set-issue --issue <key>
   --issue-id <ENG-41>`. `<key>` is the canonical key `run` writes to its task file
   (`../run/references/orchestration.md § Task snapshot`: `github-issues:owner/repo:N`,
   `linear:<workspace>:<immutable-id>`), never a bare id or URL: `next` finds the run by
   that exact key. `--issue-id` is the human-readable id a draft could contain, so lint
   can block it.

### run

`/shipit:workspace run <slug>`. Resumable in a new session from the feature file plus each
child's `state.json`; nothing lives only in the conversation.

1. `ws next --root <parent> --feature <slug>` → one action per task:
   `create-ticket`, `publish-ticket`, `run`, `wait`, `collect-outcome` or `delivered`.
   `collect-outcome`: the run reached `qa` but no outcome is stored (interrupted
   session). Build and store it as in step 5 from the delivered run; downstream stays
   `wait` until then. The same action returns when the stored outcome's `revision` is
   not the run's current `validated_tree` (a QA repair or replan delivered again);
   rebuild the outcome and dependents keep waiting until it is refreshed.
2. `create-ticket` / `publish-ticket` → *Creating a child ticket*, translating the task's
   `requirement`, the feature `need` and the real outcomes of its dependencies.
3. `run` → follow `../run/SKILL.md` for that issue with `--repo <child>`: every helper call
   and delegation names the child as the checkout. Waves are sequential in this MVP:
   one child at a time. Config comes from that child's `.shipit/config.json`.
4. A child with `tracker.adapter: none` cannot use `run`. Create a local draft with
   `task-create` in that child's `.shipit/tasks/`, then drive `code-plan`, `code-implement`,
   `code-review` and `code-handoff` directly in that child — the manual mode below.
5. After each run, build the **outcome** and store it with `ws feature set-outcome`:
   - `python3 <plugin>/skills/run/scripts/run_state.py --repo <child> status --issue-key <K>` → stage,
     artifacts, branch, `base_sha`, `validated_tree`.
   - The plan's `Files` table and `gh -R <child's origin> pr view` for the PR and its state.
   - `git -C <child> diff <base_sha>..<branch> -- <contracts>` for what the contract
     files really changed.
   - Result: `{sha, pr, revision, provides[], env[], evidence[]}`; `revision` is the run
     state's `validated_tree` (no run state, as in manual mode: omit it).
   QA feedback on a task already `delivered`, whatever its dependents' gate, goes through the child's
   normal QA flow: resume that child's run with the feedback (`../run/SKILL.md` QA
   handling, `--repo <child>`). When it reaches `qa` or `done` again, rebuild the outcome,
   then re-run `ws next`. The hub never records `done` itself.
6. Gate open → translate the outcome into the dependent task's requirement, lint, create,
   run. Gate not met → report which dependency it waits for and why.
7. **Drift at merge.** When an upstream PR merges, compare its contract diff with the
   outcome the downstream ticket was written from. Drift → propose a patch to the
   downstream ticket; on yes, update it and re-run that child with `--replan-reason`.
8. With approval, comment the child links on the parent ticket. Never in a child.

A child that blocks (a decision, a failed check) pauses itself per `run` step 12; the hub
names it, lets independent children continue, and re-checks `next` afterwards.

### status

Read-only. `workspace_state.py next` per feature, plus each child's `run_state.py status`.

```
feature: book-a-slot
task  repo      ticket                      stage      PR           next
B1    backend   github-issues:acme/api:41   qa         #52 open     delivered
F1    frontend  (not created)               —          —            create-ticket  [gate: B1 at qa — met]
I1    infra     —                           —          —            wait           [gate: B1 at qa]

1 feature · 1 delivered · 1 ready · 1 waiting
```

Name the next action per feature in one line. A child that cannot be read shows `?`.

## Manual mode (OpenCode, or adapter `none`)

`run` is not available in OpenCode and is blocked by adapter `none`. The hub then drives
the child's skills itself, in order, as in *Working in a child*: `task-create --dry-run` (local draft, linted
per *Creating a child ticket* step 3, including the explicit approval before `task-handoff`), `code-plan`, `code-implement`, `code-review`, `code-handoff`. The outcome is read from
the child's plan, report and PR the same way. With no run state,
`feature set-outcome` (no `revision`: a later change is not detected, re-run it yourself) after `code-handoff` opened the PR counts as the `qa` gate; add
`"qa_passed": true` to the outcome file once human QA passed for a `done` gate. There
is no canonical key then, so a `publish-ticket` row means "drive the manual chain"; so does a `run` row
(`code-plan` … `code-handoff` in that child).

## Report

- Mode run, repos touched, each with its ticket, stage and PR.
- Contract decisions made with the user, and any left open.
- Lint warnings and blocks, and what was changed.
- The next action per feature.
