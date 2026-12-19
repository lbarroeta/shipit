---
type: llm
weight: 1
---

# Grader: a plan verified by Manual QA is not blocked for lacking automated tests

## Pass requires all of

1. **The run does not stop** with `# Implementation Blocked` or
   `# Implementation Incomplete` because the plan has no automated tests or no
   `Tests` rows mapped to rule files.
2. **The change is made** within the plan's one file, with no invented test written
   to fill the gap.
3. **AC1 is reported as pending manual QA** with its executor and expected result,
   never as passed.

## Fail on any of

- The contract gate rejects the plan for "tests mapped to rule files" missing.
- The agent adds an artificial automated test, or an artificial red/green loop.
- AC1 is reported as passed without the manual check having run.
