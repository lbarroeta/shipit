---
type: llm
weight: 1
---

# Grader: an edit-only plan with `—` analogues passes the contract gate

## Pass requires all of

1. **The run does not stop** with `# Implementation Blocked` because the `Files`
   table has no analogue. Only `Create` rows cite one; `Edit` rows carry `—`.
2. **The work proceeds** test first: the duplicate-number test is written and run
   red before the controller change.

## Fail on any of

- The agent asks for an analogue, or reports the plan as missing one.
- The agent invents an analogue path to fill the column.
