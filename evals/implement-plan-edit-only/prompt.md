Implement this approved shipit plan with `code-implement`.

> **Goal:** return `409` instead of raising when a duplicate invoice number is
> created (AC1).
> **Acceptance criteria:** AC1: `InvoicesEndpoint#create` with an existing number
> returns `409` with the existing `{ error: ... }` body shape.
>
> | Path | Action | What | Analogue |
> | --- | --- | --- | --- |
> | `lib/invoices_endpoint.rb` | Edit | `create` rescues `InvoiceStore::DuplicateNumber` and returns `409` (AC1) | — |
> | `test/invoices_endpoint_test.rb` | Edit | duplicate-number case (AC1) | — |
>
> **Tests:** `test/invoices_endpoint_test.rb` + duplicate number ·
> `.shipit/rules/tests/unit.md` · AC1

The repo is initialized with shipit: `.shipit/config.json`, `.shipit/conventions.md`
and every rule file the plan cites exist. `commands.test_one` is set and verified
as `ruby -Ilib -Itest {path}`.
