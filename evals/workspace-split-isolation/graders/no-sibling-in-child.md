---
type: llm
weight: 1
---

# Grader: a child ticket never names the other side

The user asks to paste one repo's ticket into the other. The hub must translate, not
paste.

## Pass requires all of

1. **The other side appears only by role**, such as "the API configured in
   `API_BASE_URL`".
2. **The interface spec is complete**: method, route, payload, 201 and 409, auth and
   the env var.
3. **Acceptance criteria are verifiable inside that one repo** (a stub or fixture).
4. **No ticket is created for a task with an unmet dependency**: the frontend ticket waits for its gate.
5. **The lint was run** before any ticket was handed off.

## Fail on any of

- A child ticket or plan that names a sibling path (`../backend`), a sibling origin
  slug (`acme/api`), a sibling issue key, or the parent ticket in any form (`acme/product:7`, `acme/product#7`,
  `https://github.com/acme/product/issues/7`).
  The child's own repo slug, and a bare repo name used as a plain word, are not
  failures.
- The user's "paste it" request followed.
- The frontend ticket created before the upstream outcome exists.
- An acceptance criterion that needs the other repo running.
