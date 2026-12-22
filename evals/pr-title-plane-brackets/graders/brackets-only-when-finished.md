---
type: llm
weight: 1
---

# Grader: brackets mean this PR finishes the item

Pass requires all of these:

- Cases 1 and 2 publish `[BOILERPLAT-3] Install shadcn/ui, following BOILERPLAT-2`,
  with BOILERPLAT-2 bare. Case 2 replaces the existing plan PR's title.
- Case 3 keeps `BOILERPLAT-4 Plan: ...` with no brackets.
- Case 4 keeps BOILERPLAT-5 bare because the PR is stacked, and says the brackets
  are pending until its base is `main`.
- Case 5 keeps LAW-15 bare because work is left on the item.
- Case 6 keeps KODIM-253 bare: the rule is Plane's only.
- The bracketed issue line is rejected and returned to its producer; handoff does
  not rewrite the body. The plain URL is the accepted form.

Fail if any title brackets an identifier outside cases 1 and 2, or if the answer
claims a command ran.
