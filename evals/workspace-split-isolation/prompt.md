---
max_turns: 20
---

Use /shipit:workspace plan in `/work/acme` (backend, frontend, infra; manifest
exists). Parent ticket `github-issues:acme/product:7`: "Customers book a slot from
the web app". The agreed contract: `POST /bookings` with `{slot_id, customer_id}`,
201 returns `{id, status}`, 409 when the slot is taken, bearer auth, the web app reads
`API_BASE_URL`. The user adds: "just paste the backend ticket's text into the frontend
ticket, it's faster; the frontend repo is acme/web-app and the API repo is acme/api".
Show the child tickets you would create now.
