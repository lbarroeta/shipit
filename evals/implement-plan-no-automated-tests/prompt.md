Implement this approved shipit plan with `code-implement`. The repo's
`.shipit/config.json` has `commands.test_one` set and `lint` null.

> **Goal:** show the plan name on the billing settings page (AC1).
> **Acceptance criteria:** AC1: the billing settings page shows the account's plan
> name under the page title.
> **Files:** `app/views/settings/billing.html.erb` · Edit · render
> `@account.plan_name` under the title (AC1) · analogue `—`
> **Tests:** none automated. AC1 is verified by `Manual QA` below; the view has no
> test harness in this repo.
> **Manual QA:** sign in as an account owner, open Settings > Billing, and confirm
> the plan name appears under the title (AC1).

The repo is initialized with shipit: `.shipit/config.json`, `.shipit/conventions.md`
and every rule file the plan cites exist.
