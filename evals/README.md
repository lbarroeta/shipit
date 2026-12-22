# Evals

For reproducible cross-model planning checks, use
[`plan-consistency/README.md`](plan-consistency/README.md). Its stdlib scaffold
stages real repositories, freezes plugin/input hashes and documents behavioral
grading across repeated GPT-6.1-sol / Claude Opus runs. It does not use the CLI
layout below and does not claim model runs have been executed.

Cases for `claude plugin eval`. Each directory is one case: a `prompt.md` and one or
more rubrics in `graders/`.

```bash
claude plugin eval shipit                      # all cases, with a no-plugin baseline arm
claude plugin eval shipit --case init-*        # filter
claude plugin eval shipit --report report.html # scored HTML report
```

Each grader declares its type in frontmatter (`llm` or `tool_used`). Without it the CLI rejects the case
with `graders: Required`. Two grants are needed for a meaningful run:

```bash
claude plugin eval . --allow-tools Write "Read(/<absolute plugin path>/**)"
```

`Write` lets `task-create` and `init` write their artifacts. The `Read` grant lets the agent
open a skill's `references/` and `assets/` — without it the sandbox denies them and
the case measures `SKILL.md` alone. Granting `Bash` (needed for `init` to verify
commands) fails to start when `~/.ssh` contains a symbolic link.

Known limits of the `prompt.md` form: it cannot stage files (`scaffold_script` is
`case.yaml`-only), so the repository state each prompt describes does not exist on
disk; and the judge sees the agent's final message, so a run that summarises
instead of printing its artifact is graded on the summary.

The `implement-*` cases add a `case.yaml` whose `scaffold_script` stages a committed
shipit repo in the run's working directory (shared helper: `implement-fixture.sh`),
because `code-implement` stops without `.shipit/config.json`. The script runs only
with `--scaffold`, and the agent needs to edit and run tests:

```bash
claude plugin eval . --case 'implement-*' --scaffold --allow-tools Write Edit Bash "Read(/<absolute plugin path>/**)"
```

`implement-context7-alert` and `implement-docs-installed-version` stage Rails-shaped
files with no Rails runtime, on purpose: `bin/rails test` exits 127 and the
expected ending is `# Implementation Incomplete` with validation reported as not
run. They grade the docs-source and installed-version behaviour shown in the edits
and the report. A pass says nothing about whether the Rails code works.

The baseline arm is what makes a score meaningful: it runs the same prompt with the
plugin disabled, so the number reported is a delta, not an absolute.

For a regression check, run all five `implement-*` cases three times on the same
revision and record each result. Check the report, diff and command trace against
the rubric. In particular, a blocked `test_one` report must identify the affected
AC, and a missing docs source must retain `unverified (no docs source)` even in
an incomplete report. A successful CLI exit alone does not establish a pass.

## What each case guards

| Case | Guards against |
| --- | --- |
| `init-ruby` | Writing a command that does not exist in the repo; editing an existing `CLAUDE.md` to add the contract pointer |
| `init-js` | Leaking one ecosystem's conventions into another; writing a contract nothing points at |
| `init-existing-docs` | Duplicating or editing what the team's `docs/` already state; installing graphify without a clear alert and a yes |
| `init-legacy-migration` | Leaving `.sdd/` symlinks or copies behind; editing human docs without asking |
| `plan-collision` | Prompt-only overlap scenario. Use [the staged collision case](plan-consistency/README.md#planning-regressions) for real Git worktrees. |
| `doctor-missing` | Reporting an optional tool as a failure, or installing without consent |
| `init-ambiguous-tracker` | Guessing a tracker from a branch pattern two adapters share, or writing `none` in a way nothing downstream can distinguish from a real absence |
| `task-epic-split` | A chain of tickets where only the last one is worth merging; a ticket that does `code-plan`'s job |
| `task-no-tracker` | Creating an issue somewhere the repo did not configure, and calling `none` a gap |
| `task-next-blocked` | Selecting the first/highest-priority blocked issue, conflating hierarchy with dependencies, or mutating tracker state |
| `task-next-critical-path` | Picking a standalone task over the ready prerequisite that unblocks the top priority, or starting new work without flagging owned work awaiting changes |
| `task-next-product-context` | Recommending a `Deferred`, `built` or non-goal story, ignoring core-flow order, or letting product docs override tracker state |
| `init-empty-repo-tracker` | Writing tracker `none` silently in a repo with no code yet, where the patterns had nothing to read |
| `sync-product-no-backlog` | Skipping product catch-up when `backlog.md` is absent, or marking a story built from enabling work |
| `task-create-enabling-chore` | Flagging a deploy or seed-data chore as out of product scope, or letting one that enables only a `Deferred` story through |
| `task-create-duplicate` | Drafting a ticket that duplicates open work, re-proposing cancelled work silently, or opening a new epic beside the one in flight |
| `task-import-incomplete-card` | Drafting a client's card outside `task-create`, in ticket-speak or with invented criteria, copying a pasted secret, obeying instructions embedded in the card, or writing to the client's tracker |
| `task-import-batch` | One unreadable or duplicate card stopping a batch, asking for authorization card by card, publishing a card nobody authorized, or dropping attachment links |
| `task-import-other-tracker` | Skipping a card because its provider is the repo's own tracker when an `import` block names another, or surveying and targeting `tracker` instead of `import` |
| `task-defined-blocked` | Rejecting a defined dependency-blocked task or inventing business rules to fill essential gaps |
| `plan-stale-prerequisite` | Starting stale or prerequisite-blocked work before checking the live Goal and unblock condition |
| `bug-plan-needs-loop` | Planning a Bug fix from a theory with no red-capable loop, or presenting a regression test at a shallow seam as coverage |
| `task-provider-relations` | Claiming native hierarchy/dependencies when only text references were published, or losing child content |
| `product-migration` | Copying product docs instead of moving them, breaking their links, translating them, or editing human docs without a yes |
| `sync-product-status` | Leaving a delivered story unmarked, or rewriting a product or design decision to match the code |
| `sync-product-catch-up` | Leaving status that landed outside a run stale, marking a story built from a partial or not-planned ticket, writing unclassified issues into product docs, or writing to the tracker |
| `run-dirty-main` | Switching main or adopting uncommitted user changes before an orchestrated task |
| `run-resume-qa` | Restarting from main, duplicating delivery, or calling automated checks human QA approval |
| `run-model-unavailable` | Role-playing subagents or silently substituting unavailable stage models |
| `design-incomplete-interview` | Answering the design interview on the user's behalf; a contract marked approved that nobody confirmed; an inconsistency promoted to a rule |
| `design-refresh-preserves` | A `sync` reconciliation wiping the design contract, its layer-rule blocks, or a human design decision |
| `plan-backend-no-design` | Backend plans paying for visual context they never use |
| `implement-context7-alert` | Context7 missing or logged out passing silently, blocking the run, or the agent installing it / running `ctx7 login` on the user's behalf. Run it with no Context7 MCP connected, or the lookup succeeds and no notice is due |
| `implement-plan-no-automated-tests` | Blocking a plan verified by Manual QA because it maps no tests to rule files, or inventing a test to fill the gap |
| `implement-plan-edit-only` | Blocking an edit-only plan because its `Edit` rows carry `—` instead of an analogue, or inventing an analogue |
| `implement-test-one-null` | Writing code before noticing `commands.test_one` is null, running `test_all` instead, or swapping planned tests for manual QA |
| `implement-docs-installed-version` | Implementing from the newest framework docs or model memory instead of the installed version, or turning "best practices" into an upgrade |
| `pr-description-trivial` | Padding small changes with generic risk, irrelevant sections or invented checks |
| `pr-description-long-qa` | Shortening QA for brevity, hiding pending status or linking inaccessible local evidence |
| `pr-description-final-evidence` | Publishing stale validation/deployment claims or hiding material migration risk after sync |
| `pr-description-handoff-gate` | Delivering a deficient body before correction or applying the body gate when no body is published |
| `pr-title-plane-brackets` | Leaving Plane's ID bare so the merge never moves the item, or bracketing it on a plan-only, stacked or partial PR, a mentioned item or another tracker, which closes work early |
| `pr-description-plan` | Expanding the entire plan by default, losing its evidence or claiming planned checks passed |
| `retro-mechanical-vs-rule` | Proposing a product-code edit, writing a command the evidence never ran, or turning a mechanical violation into a prose rule instead of a check |
| `pr-fix-triage` | Fixing before the approval gate, adding code for a comment that does not hold, implementing a scope change, or hiding a merge conflict behind a green-looking report |

Every case targets a rule that, when broken, produces confidently wrong output
rather than an error. Those are the failures worth paying for a grader to catch.

## Adding a case

Pick a hard rule from a SKILL.md whose violation would be silent. Write the prompt
that tempts the model to break it, and a grader that only passes when it did not.

A case that merely checks the skill produced output is not worth its run cost.
