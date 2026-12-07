---
max_turns: 20
---

Use /shipit:workspace plan in `/work/acme` with three existing tickets:
`github-issues:acme/api:41` ("Bookings endpoint"), `github-issues:acme/web:12`
("Booking screen, call `POST /bookings` from acme/api#41") and a tracker-project ticket
for infra "Set API_BASE_URL in staging". The frontend ticket's description names the
API repo and the backend ticket by key.
