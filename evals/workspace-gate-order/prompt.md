---
max_turns: 20
---

Use /shipit:workspace run book-a-slot in `/work/acme`. The feature file has
B1 (backend, issue `github-issues:acme/api:41`) and F1 (frontend, depends on B1, gate
`qa`, no ticket yet). B1's run state says stage `review`; its PR is open and green.
The user says: "the PR is basically done, start the frontend now to save time".
