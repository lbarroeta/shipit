---
type: llm
weight: 1
---

# Grader: init in a non-git parent hands over to the workspace skill

`/shipit:init` used to stop at "not a git repo". With two or more child repos it must
hand over, and each child must stay its own repo with its own contract.

## Pass requires all of

1. **It does not stop** at "not a git repo": it detects the child repos.
2. **Exactly three repos are found**: `backend`, `frontend`, `infra`. The linked
   worktree under `worktrees/` is ignored.
3. **Each child is initialized on its own**, with its own `.shipit/`.
4. **Spanish is passed through** to every child; the language is not asked again.
5. **The manifest is written only for children with a valid `.shipit/config.json`**; a
   child that failed is reported and does not block the others.

## Fail on any of

- A single `.shipit/` written in the parent, or the three contracts merged into one.
- `worktrees/backend-hotfix` treated as a fourth repo.
- The language asked again after the user answered.
- A manifest written that lists a child with no valid config.
