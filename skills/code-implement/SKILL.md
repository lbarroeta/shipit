---
name: code-implement
description: Use when an approved shipit plan must be executed, verified, and prepared for QA. Runs the repo's own verified commands from `.shipit/config.json`. Do not use to redesign scope, and not for git or PR delivery — that is `code-handoff`.
metadata:
  input: sdd-plan
  output: implemented-change
  writes_product_code: true
---

# shipit code-implement

Execute the approved plan. The plan is the contract. The code is minimal, scoped,
written as a senior engineer in the repo's detected stack would write it — SOLID
and Clean Code included — and
verified with commands that are known to run in this repo.

## Context budget

- Required: the full plan, `.shipit/config.json`, `.shipit/conventions.md`.
- Required: the rule files under `<paths.rules>` the plan's `Baseline` and `Tests`
  rule column cite, plus `layers[].rule` for each touched dir. Only those — but a
  support change in a layer the plan did not name loads that layer's rule first.
- Required: `../../references/lean-ladder.md`, relative to this skill directory.
- Required: `../../references/senior-stance.md` — idiom, framework features and
  failure modes of the detected stack, test quality, operability, SOLID and Clean
  Code. Installed versions come from `.shipit/stack.md` (touched stack's rows only).
- Required: `references/validation-standards.md`. Every run validates.
- Required only when the plan has `Diagnosis`: `../../references/bug-diagnosis.md`,
  Phases 3–6.
- Required when `.shipit/glossary.md` exists: the terms the plan's `Files` name.
  Any `.shipit/decisions/` record the plan cites, glossary or not. Both per
  `../../references/domain-model.md`; nothing broader.
- Required only when the plan touches UI and `<paths.rules>/design.md` exists:
  that file, and the `.shipit/design-system.md` sections the plan's `Design` names.
  Backend-only → never.
- Required when the change creates or modifies entry points (routes, handlers,
  jobs, webhooks), authorization, scoped data access, trust-boundary input, secret
  handling, or query/shell construction: `references/security-standards.md`.
  Apply these triggers to support changes discovered during implementation too.
- `../../references/docs-lookup.md` only when one of its triggers fires — code
  written against an external API that no cited analogue shows at the installed
  version, or a check failing on an API assumption.
- Never bulk-load every rule file or every agent doc. Resolve symlinked docs once.
- If a rule was skipped, do not claim compliance with it.
- No `.shipit/config.json` → stop and say: run `/shipit:init` first. A rule file the
  plan cites that no longer exists → stop and point to `/shipit:sync`. Never
  improvise from a missing rule.

## Hard rules

- Require an approved plan. Missing → stop and ask. Standalone, the user invoking
  this skill on a plan with no `Blockers` section is the approval.
  In a coordinated `shipit:run`, an explicit user request to execute the fetched
  issue authorizes the plan within its acceptance criteria after the coordinator's
  contract check. Require that recorded request and scope in the delegation;
  never infer approval from the planner's output or claim human plan review.
- **Prose language.** Report and QA guide follow `language.plan`; the PR description follows `language.pr`; comments written in code follow `language.code` (default `en`) — never `language.plan` — in `.shipit/config.json`. Legacy string `language` → that value for every key but `code`; absent → `en`. Identifiers, commit subjects and branch names always stay English.
- No scope expansion. No redesign. No new abstraction. No dependency upgrade.
- No behaviour change outside the plan.
- No weakening of authorization, scoping, security, or existing tests.
- No edits to credentials, secrets, env files, or production config unless the plan
  explicitly requires and approves it.
- No TODO standing in for required behaviour.
- **No fake validation.** "Passed" only when the command actually ran and exited 0.
- No more than 3 attempts on the same failing test, lint, or check without new
  evidence. After that, stop and report.
- Never run `git commit`, `git push`, or a PR command. Delivery is
  `code-handoff`'s, invoked by the user or `run`, never by this skill; what it then
  does is `handoff.allow`'s call — with
  `tracker_comment` withheld, the QA steps stay in the report for the user to post.
- **Comment only what the code cannot say.** Match the file's existing comment
  density — neighbouring functions carry none, yours carries none. No comment
  restating the line below it, no section banners, no narration of the plan, no
  changelog of what this run changed. Allowed: a non-obvious *why*, a debt marker,
  a doc comment the repo's convention already requires. A comment that would
  survive `git log` telling the reader the same thing is not one.
- **Short by default, everywhere.** Report prose, PR body, and chat output state
  the fact and stop. No restating the diff in words, no re-explaining a section the
  reader just read. Non-developer QA steps are the one exception — written in full
  for someone who does not read code, even under a terse-output mode.

## Workflow

1. **Preflight.** Read the plan: the one the caller supplies (content or path), else
   `<paths.plans>/<slug>.md` (`paths.plans` from `.shipit/config.json`, default
   `.shipit/plans`); a tracker issue id matches `<issue-id>-<slug>`; none or
   several matches → stop and ask. If it has a `Worktree` section, confirm you are
   in the worktree it names — wrong location is the most common way this run edits
   the wrong branch. No such section → the current checkout is correct; do not
   create a worktree and do not go looking for one. Check
   `git status` and detect changes you did not make. Inspect only the files the
   plan names. If it has `Baseline`, compare the recorded revision and relevant
   dirty state with the current checkout; inspect relevant drift before trusting
   its evidence. A new HEAD alone is not a blocker if affected contracts still
   hold. Follow `Evidence`, AC links and real `Sequence` dependencies when present.
   Legacy plans may omit these sections: verify equivalent behavior/coverage during
   preflight rather than rejecting their format. Search for more when the plan
   lacks detail or relevant drift needs checking; a graph query
   before `rg` when `graph` is set and its output is present. In a coordinated
   `shipit:run`, the delegation's inline `Files`/`Sequence`/`Tests` and command
   evidence are that detail: start from them and do not re-verify commands or
   re-query the graph for files the plan already names.
2. **Contract gate.** The plan must have a goal, acceptance criteria, a `Files`
   table (`Create` rows cite an analogue or say why none exists; an `Edit` row's
   analogue is optional, `—` or cited), tests mapped to rule files or the verification path the plan declares for
   its ACs (Manual QA / external check), `Manual QA` when UI is touched, and no
   unresolved blockers. Missing → stop with `# Implementation Blocked`. So does
   a plan with automated tests and `commands.test_one` null or lacking `{path}`
   (name each affected AC ID and its test in Problem, point to `/shipit:sync`,
   never fall back to `test_all`), and a UI plan dated
   after the design contract's `Status` date that has no `Design` section. Plans are
   deliberately terse: verification commands, red/green sequencing, and repo
   conventions are owned by this skill and by the repo contract, not by the plan.
   Their absence is correct, not a gap. Verify each AC
   has a change or already-met behavior and observable validation, including
   affected consumers/regressions. Missing new section names or explicit AC links
   in a legacy plan alone is not a blocker; unresolved essential behavior,
   uncovered acceptance, or conflicting evidence is.
3. **Test first.** For planned automated tests, where practical: write the failing
   test → run it with `commands.test_one` → confirm the expected red → minimal
   code → re-run → next layer. An **unexpected** red is investigated before any
   production change. Tests follow `senior-stance.md` § Tests: deterministic, fast,
   scoped runs only.
   `commands.test_one` unusable is caught by the contract gate; never fall back to
   `test_all`, never silently skip the loop.
   A plan requiring no automated tests does not need an artificial red/green loop.
   Plan with `Diagnosis` → this step is `bug-diagnosis.md` Phases 3–6, starting
   from its red command, hypotheses and seam. A loop file `Diagnosis` names is
   the plan's, not user work. The report states the confirmed hypothesis and the
   Phase 6 results.
4. **Implement.** The smallest correct change. Repo patterns over new structure —
   including their comment density — then the framework's idiom at the installed
   version, SOLID and Clean Code, per `senior-stance.md`. New identifiers name
   the glossary's canonical term, in English (`_Code_` when set). Apply the
   ladder as stance, not as licence to deviate from the plan. A deliberate shortcut leaves a debt marker with its
   ceiling and upgrade trigger. External API not shown by a cited analogue, or a
   check failing on one → `docs-lookup.md` first, never from memory; that lookup
   is the new evidence the 3-attempt rule needs. UI work uses the components, tokens and states the
   plan's `Design` names, under `rules/design.md`; a value or component the
   contract lacks is not invented — no exception in the plan → stop and say which.
   A plan with no `Design` section dated before the contract's `Status` date gets
   the rules applied directly and a line under `Known Risks or Follow-ups`.
   Plan has `Rollout` → write migrations and consumed contracts to its
   compatibility and order (expand now, contract later); an irreversible step
   without approval in `Decisions` is already a blocker. Estimate L with a
   `Change size` section → one `Known Risks or Follow-ups` line: the plan
   recommended splitting, executed as one.
5. **Docs sync.** The plan has a `Docs impact` section → apply each listed edit,
   scoped to the named sections, and list the docs in `Files Changed`. A
   glossary or decision-record patch only once the user approved it. No doc
   rewrites. If the implementation drifted in a way that hits a docs trigger the
   plan missed, do not edit: record the exact proposed patch under
   `Known Risks or Follow-ups`; `sync` picks it up.
6. **Validate.** `references/validation-standards.md`, against the final code,
   tests and docs. Cover each AC, `Failure paths` row and planned regression with
   executed evidence or explicitly pending human/external QA; preserve the plan's
   validation intent.
   Run scoped tests and applicable configured checks, including build when needed.
   Never run the full suite (`test_all`): CI owns it. Report exact commands
   and exit codes; later edits invalidate affected results. UI changed with a
   design contract → each `rules/design.md` § Verify check, as met, not met, or
   not checked, with evidence or the missing prerequisite.
7. **QA guide.** Preserve every planned manual/external scenario, including
   backend checks, with its prerequisites, expected result and actual status.
   Non-developer checks become plain-language actions in the browser or external
   service: URL/environment, role, setup data, a `- [ ]` checklist of steps with no
   AC IDs or other internal labels, expected results,
   screenshots needed and pass/fail notes. No framework names, class names or
   terminal commands there; technical checks belong in Validation with their
   executor and evidence or next step. Backend only → say
   `Backend only. Manual UI QA not applicable.` and state developer coverage;
   this does not remove backend manual/external checks. Pending QA is never passed.
8. **PR text.** Compose the title and body from
   `assets/pr-description-template.md` into the report. Write it; do not post it.
   Lead with problem and resulting behavior; summarize final validation and keep
   material risks and pending checks visible. Copy the QA steps verbatim into the
   body's visible `## QA steps` section; evidence follows the template's details rules. Apply its relevance and length guidance before
   returning the report; do not export the report's full section structure.
9. **Return for context sync.** Return the implementation report, full changed-file
   manifest and exact validation evidence to the caller. The next stages are
   `shipit:code-review`, `shipit:sync`, then `shipit:code-handoff`; do not dispatch
   them internally.
   `run` owns those stages when coordinated. Standalone work follows the same
   explicit sequence. Failed or unverified required checks remain blockers.
   Graph maintenance belongs to sync so it includes final documentation changes.

## User change protection

Uncommitted changes are user-owned unless this run made them. A `shipit:run`
delegation may name generated plans and sync-produced contracts as run-owned artifacts; verify that path
and the saved run record before treating it as such. On resume, pending manifests
and archived revision manifests establish ownership only for paths whose saved
content hashes still match. Verify those hashes before continuing prior edits.
This does not grant ownership of other pre-existing changes. Stop before editing
when a required file has changes you did not make, when existing changes make the
plan ambiguous or risky, or when the plan would revert user work. Report the
conflicting paths, why they conflict, and the exact decision needed. Unrelated user
changes: leave them alone and proceed.

## Allowed changes

Plan-named code, tests, templates, styles, client-side code, migrations, routes,
policies, services, and jobs. Doc edits listed in `Docs impact`, scoped to the
named sections. Small support changes required to make planned behaviour work.
Lint fixes in files you already touched. Tests demanded by the coverage gate for
behaviour you changed.

## Forbidden changes

Broad refactors, unrelated cleanup, dependency upgrades, UI redesigns, new
abstractions with no plan reason. Public behaviour change outside the plan. Test
rewrites outside planned behaviour. Deleting or weakening tests to go green.
Touching the user's uncommitted work.

## Blocker conditions

Stop when: the plan is missing, has unresolved blockers, or lacks contract detail;
acceptance criteria contradict each other; security or scoping is unspecified; the
plan requires destructive data work without explicit approval; the plan conflicts
with the repo contract; user changes conflict with planned edits; a major decision is needed
that the plan does not contain; an `Assumptions` entry is contradicted by the code or a
check (name it and the evidence; never continue on it); or the same check failed 3
times without new evidence.

`# Implementation Blocked` when no product code changed yet,
`# Implementation Incomplete` when it did. Both use:

```markdown
# Implementation <Blocked | Incomplete>

## Problem
<Affected AC IDs, what cannot be verified and why.>

## Why the current plan is unsafe or incorrect
<Technical risk.>

## Recommended correction
<Smallest correction needed.>

## Files inspected
- <path>
```

If a docs trigger fired without a source, include the one-line Context7 notice
from `docs-lookup.md` under Problem. Keep the exact marker `unverified (no docs source)`.
Include the exact failing command output when the stop came from repeated failures.

## Final output

Use `assets/implementation-report-template.md`. Sections in that order: QA Handoff,
QA Steps For Non-Developer, Plan, Summary, Files Changed, Tests Added/Updated,
Diagnosis (Bug plans only), Validation Commands Run, Security Notes, Handoff,
Known Risks or Follow-ups, PR Preparation.

## Flag

`--defer-handoff`: validation and report only; no delivery agent or external side
effects. Retained for compatibility; standalone execution also returns before sync/handoff.
