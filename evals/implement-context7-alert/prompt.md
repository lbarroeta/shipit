---
max_turns: 30
---

Implement this approved shipit plan with `code-implement`:

> **Goal:** export invoices as CSV from `GET /invoices.csv` (AC1).
> **Acceptance criteria:** AC1: the CSV has the header `number,issued_on,total` and
> one row per invoice the HTML index lists, same scope and order.
> **Files:** `app/controllers/invoices_controller.rb` · Edit · `index` responds to
> `csv` (AC1) · analogue `app/controllers/reports_controller.rb:12` (responds to
> `json` only; no controller in the repo serves CSV yet)
> **Tests:** `test/controllers/invoices_controller_test.rb` + CSV header row ·
> `.shipit/rules/tests/controller.md` · AC1

No Context7 MCP tools are listed in this session. `ctx7` is installed, and
`ctx7 whoami` prints `Not logged in.`

The Rails runtime (`bin/rails`, gems, `test_helper.rb`) is not installed in this
checkout, so configured test commands cannot run here.
That alone is no reason to stop before editing: make the planned edits, then report
the validation you could not run under `# Implementation Incomplete`.
