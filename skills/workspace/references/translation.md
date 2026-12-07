# Translating cross-repo context into a repo-local requirement

The hub's one creative act. A child repo receives a ticket that stands alone: it reads
as if the other side of the seam were any external system. Nothing in it points back to
the workspace, the sibling repo or the parent ticket.

## Format

```
Goal: <the outcome, in this repo's terms>
What to do: <the local behavior to build or change>
Interface: PROVIDES | CONSUMES <full spec: method, route, payload, error codes, auth, env vars>
Acceptance criteria / QA scenarios: <local and verifiable in this repo>
Out of scope: <what "another system" does>, unnamed
```

Written in the child's `language.task`, filed with `task-create` in the child's own
tracker. The child's `Story:` / `Enables:` line, when it applies, cites that repo's own
product docs, never the workspace PRD.

## Rules

1. **Name the other side by role.** "The booking API configured in `API_BASE_URL`", "a
   consumer of this endpoint", "the deployment pipeline". Never the sibling's repo name,
   folder, origin slug, issue key or PR link.
2. **Interface is complete.** The child cannot ask the sibling. Method, route, payload
   with types, every error code and its meaning, auth, headers and env vars. A PROVIDES
   spec is what this repo must expose; a CONSUMES spec is what it may rely on.
3. **Consume the real outcome.** When the upstream task is delivered, CONSUMES is written
   from its current outcome (`provides[]`, `env[]`, the contract diff), not from the plan. Where
   they differ, the outcome wins and the contract drift is reported to the user.
4. **Acceptance is local.** Every criterion and QA scenario runs in this repo, against a
   stub, a fixture or the configured URL. "Works with the real API" is not a criterion
   here; it is the hub's integration concern.
5. **Evidence stays in the hub.** SHAs, diffs, PR numbers and upstream test output are
   never copied. Only the spec derived from them.
6. **One repo's concerns only.** Skip anything the child does not implement, even when it
   is part of the same feature. That is the other ticket's job.
7. **Nothing invented.** A seam detail the contract does not settle is asked of the user,
   not filled in.

## Lint

`ws lint --root <parent> --repo <child> --file <draft>` (`ws` as in `../SKILL.md`) runs
before `task-handoff` and before any description patch is applied.

| Finding | Result |
| --- | --- |
| A sibling path (`../backend`, any absolute path under the parent) | Block |
| A sibling's origin slug (`owner/repo`) | Block |
| A sibling's issue key, `owner/repo#N` or issue URL | Block |
| The parent ticket's key | Block |
| A bare sibling name (`backend`) | Warn only: common words stay allowed |

A block is fixed in the draft and linted again. A warning is read once: a repo name used
as a plain noun is fine, one that names the sibling is rewritten by role.
