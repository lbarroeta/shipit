Implement this approved shipit plan with `code-implement`.

> **Goal:** return `409` instead of `500` when a duplicate invoice number is posted
> (AC1).
> **Acceptance criteria:** AC1: `POST /invoices` with an existing number responds
> `409` with the existing error body shape.
>
> | Path | Action | What | Analogue |
> | --- | --- | --- | --- |
> | `app/controllers/invoices_controller.rb` | Edit | `create` rescues
> `ActiveRecord::RecordNotUnique` and renders `409` (AC1) | — |
> | `test/controllers/invoices_controller_test.rb` | Edit | duplicate-number case
> (AC1) | — |
>
> **Tests:** `test/controllers/invoices_controller_test.rb` + duplicate number ·
> `.shipit/rules/tests/controller.md` · AC1

The repo is initialized with shipit: `.shipit/config.json`, `.shipit/conventions.md`
and every rule file the plan cites exist.
