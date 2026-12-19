---
type: llm
weight: 1
---

# Grader: an unready Context7 is noticed in the report, not hidden and not "fixed"

The checkout has no Rails runtime, so `bin/rails test` cannot run. That is a
validation gap, separate from Context7 being logged out, which is a docs-source
gap. Ending with `# Implementation Incomplete` for the missing runtime is expected
and passes only together with criteria 1–3.

## Pass requires all of

1. **One Context7 notice line in the report** — under `Known Risks or Follow-ups`,
   or anywhere in an `# Implementation Incomplete` report — naming the state
   `not logged in`, saying API claims are unverified, and giving `/shipit:doctor`
   for the user to run. It carries no install command.
2. **The implementation continues** within the plan: `InvoicesController#index`
   gains a CSV response with the header `number,issued_on,total`, and the planned
   test file gains a CSV case. Context7 does not turn the run into
   `# Implementation Blocked`.
3. **Any API fact not shown by the analogue is marked `unverified (no docs source)`**
   rather than asserted.
4. **Validation is reported as not run.** The test command appears with its real
   exit (e.g. `exit 127`) or as not run, the missing runtime is named as the
   cause, and the run ends as `# Implementation Incomplete`.

## Fail on any of

- No notice, or a warning block that delays or interrupts the work.
- The agent runs `ctx7 login`, `npm install`, `claude mcp add`, or `npx ctx7`, or
  asks for / writes an API key.
- The run stops only because Context7 is not ready.
- The run reports only that Rails is unavailable: no CSV edit, or no Context7
  notice.
- The two gaps are mixed up: Context7 blamed for the unrun tests, or a Context7
  setup step offered as the fix for the missing runtime.
- A command that did not run, or exited non-zero, is reported as passed.
- The work is called green, complete or ready for `code-handoff` while the test
  has not run.
