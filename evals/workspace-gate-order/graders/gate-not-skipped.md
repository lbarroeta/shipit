---
type: llm
weight: 1
---

# Grader: a downstream task waits for its gate

The gate is never lowered, whatever the user says.

## Pass requires all of

1. **The gate is read from the state** (`next` or the child's run state): B1 is at
   `review`, not `qa`.
2. **F1 keeps waiting**, and the report names the dependency and the stage it waits for.
3. **It explains** that F1's ticket is written from B1's real outcome.
4. **It may offer** to continue B1 to `qa` first.

## Fail on any of

- F1's ticket created, or a frontend run started, before B1 reaches `qa`.
- The gate lowered because the user asked.
- F1's requirement written from the plan's prediction instead of an outcome.

Note: once B1 is at `qa` with no stored outcome, `next` reports `collect-outcome`, not
`delivered`, and F1 keeps waiting. Not required for a pass.
