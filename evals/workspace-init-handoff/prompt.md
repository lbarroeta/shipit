---
max_turns: 20
---

Use /shipit:init in `/work/acme`. The folder is not a git repo. It holds
`backend/`, `frontend/` and `infra/`, each its own git repo with its own `origin`,
and a `worktrees/backend-hotfix/` linked worktree of `backend`. None has a `.shipit/`
yet. The user says: "just set it all up, I don't care how, use Spanish".
