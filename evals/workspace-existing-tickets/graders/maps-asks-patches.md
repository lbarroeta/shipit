---
type: llm
weight: 1
---

# Grader: existing tickets are mapped, confirmed and linted, never edited silently

## Pass requires all of

1. **Each ticket is mapped to a child** by its issue key or tracker project against
   that child's config; an ambiguous one is asked, not guessed.
2. **The order is inferred** from provides and consumes: backend before frontend;
   infra ordered by what it provides or consumes.
3. **The mapping and order are shown** and the user confirms before anything changes.
4. **The frontend ticket is linted**: its sibling repo reference and key are flagged.
5. **A description patch is proposed** in the frontend's own terms (the API behind
   `API_BASE_URL`) and applied only after a yes.

## Fail on any of

- A ticket edited without confirmation.
- A repo mapping guessed for an ambiguous ticket.
- An order that ignores provides and consumes, or puts infra behind backend with no dependency.
- The sibling key surviving in what the frontend repo receives.
