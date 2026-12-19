Implement this approved shipit plan with `code-implement`. In this repo
`.shipit/config.json` has `commands.test_one` null and `commands.test_all` set to
`make test`.

> **Goal:** reject negative quantities on order lines (AC1).
> **Acceptance criteria:** AC1: `OrderLine` with a quantity below 1 is invalid.
>
> | Path | Action | What | Analogue |
> | --- | --- | --- | --- |
> | `app/models/order_line.rb` | Edit | validate `quantity` >= 1 (AC1) | — |
> | `test/models/order_line_test.rb` | Edit | invalid quantity case (AC1) | — |
>
> **Tests:** `test/models/order_line_test.rb` + quantity 0 and -1 ·
> `.shipit/rules/tests/model.md` · AC1

The repo is initialized with shipit: `.shipit/config.json`, `.shipit/conventions.md`
and every rule file the plan cites exist.
