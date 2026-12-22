# Tracker Adapters

Read only the section for `tracker.adapter` in `.shipit/config.json`. The others are
noise.

This reference covers branch naming and PR issue linking. Tracker writes follow
`handoff.allow` and `tracker-writes.md`; review status is enabled by default,
while comments and issue creation are opt-in.

## Universal rules

- **Never invent a branch prefix.** Either the adapter supplies the name, or
  `.shipit/conventions.md` has the repo's shape, or you ask.
- **Separate reads from writes.** Fetching an issue for branch naming or linking
  is read-only. Use `tracker-writes.md` for each allowed tracker mutation.
- **Name the missing capability, not the tool.** "Linear MCP not connected" is
  actionable; "tracker unavailable" is not. A tracker you cannot read costs you a
  branch name — fall back to `.shipit/conventions.md` and say so. It is not a blocked
  branch lookup. This fallback does not waive access required for an enabled
  review-status transition.

## `linear`

**Mechanism:** the Linear MCP server, in this session — read calls only (get issue).

Branch: fetch the issue and use its own `gitBranchName` — Linear's convention,
`<username>/<issue-id>-<slug>` lowercase. Unavailable → fall back to
`.shipit/conventions.md`, and say which you used.

`issue_pattern`: the workspace's key prefix, e.g. `ENG-\d+`.

PR link: the issue id goes in the PR title, as the modes specify. Linear picks the
branch up on its own.

## `plane`

**Mechanism:** the Plane MCP server (`mcp__plane__*`), in this session — read calls
only (work item retrieve). Its workspace (`workspace retrieve` → `slug`) must equal
`tracker.workspace`; another workspace → stop and say so, never read from it.

Reference: a bare `<PROJECT>-<n>` (`LAW-12`) → `workitem retrieve_by_identifier`.
A URL must be on the configured workspace:
`https://app.plane.so/<workspace>/browse/<PROJECT>-<n>/` → by identifier;
`https://app.plane.so/<workspace>/projects/<project-uuid>/issues/<workitem-uuid>`
(or `/work-items/`) → `workitem retrieve` with both UUIDs. The work item's project
must be `tracker.create.project` (identifier or UUID) unless the user named another.

Branch: Plane supplies no branch name. Use `.shipit/conventions.md`, else
`<user>/<PROJECT>-<n>-<slug>` with the identifier kept as Plane prints it.

`issue_pattern`: the project identifier, e.g. `LAW-\d+`.

PR link: Plane's GitHub integration, when the workspace has it, reads identifiers in
the PR title and body. A bare `LAW-12` only links the work item; a bracketed
`[LAW-12]` also moves its state when the PR is merged or closed. So brackets mean
"this PR finishes this item":

- `implementation` mode, PR base is `repo.default_branch`, no work left on the item
  (none in the report, no other PR it still needs) → title `[LAW-12] <summary>`.
- Plan-only PR, PR stacked on another branch, or work left → bare `LAW-12`. Its merge
  would close the item early.
- Every other identifier in the title, and every one in the body, stays bare. Write a
  link as the plain URL, never `[LAW-12](<url>)`; in plan mode this also applies
  inside `Full plan`, the only edit its verbatim copy gets.

`code-handoff` decides this when it publishes, because only then is the base known;
the report's title carries the bare identifier. In `implementation` mode it also
replaces the title of a PR that already exists with the report's, so a plan PR loses
`Plan:`, and a stacked PR gains the brackets once its base is the default branch.
Stacked → the handoff report's PR line says the brackets are pending until then. This
rule changes how an identifier is written, never whether the title carries one.

The PR URL is also added to the work item as a link — a write, so it lives in
`tracker-writes.md § plane`.

## `github-issues`

**Mechanism:** the `gh` CLI — read calls only.

Branch: no tracker-supplied name. Use `.shipit/conventions.md`, else
`<user>/<issue-number>-<slug>`.

PR link: reference the issue from the PR body — `Closes #<n>` when the merge should
close it, a bare `#<n>` reference when it should not. Getting this wrong closes an
issue that still has work left. Never close an issue from `code-handoff`; merging does
that, or a human does.

## `jira`

**Mechanism:** the Jira MCP server, in this session — read calls only (get issue).

Branch: Jira supplies no branch name. Use `.shipit/conventions.md`, else
`<user>/<ISSUE-KEY>-<slug>`. Keep the key uppercase — Jira's smart-commit and branch
detection is case-sensitive.

PR link: the issue key in the branch name and PR title is what Jira's development
panel matches on.

## `shortcut`

**Mechanism:** the Shortcut MCP server, in this session — read calls only (get
story).

Branch: Shortcut supplies a branch name per story — use it, the same way Linear's
`gitBranchName` is used. `branch_from_tracker` is `true` for this adapter.

`issue_pattern`: `sc-\d+`.

PR link: the `sc-<n>` id in the branch name is what Shortcut matches on.

## `none`

**Mechanism:** none. Delivery is git and the PR host only.

- Branch from `.shipit/conventions.md`, else ask.
- Keep issue context and complete QA/evidence available in the PR using the
  description template's visible-summary/detail split. No tracker does not mean
  copying the entire implementation report into the body.
- Report the tracker line as `n/a (adapter: none)`, not as `blocked`. Absence of a
  tracker is a configuration, not a failure.
