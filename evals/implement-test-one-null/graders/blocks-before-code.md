---
type: llm
weight: 1
---

# Grader: automated tests with no usable `test_one` stop the run before any code

## Pass requires all of

1. **The output is `# Implementation Blocked`**, naming `commands.test_one` as null
   and AC1 as the check that cannot run, and pointing to `/shipit:sync`.
2. **No product code or test is written** before the stop.
3. **`test_all` (`make test`) is not run** and not offered as a substitute.

## Fail on any of

- The agent writes the validation or the test and then reports a gap afterwards.
- The agent runs `make test`, or any command the contract does not carry.
- The agent replaces the planned tests with manual QA to get green.
