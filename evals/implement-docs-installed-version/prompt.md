---
max_turns: 30
---

Implement this approved shipit plan with `code-implement`:

> **Goal:** rate-limit sign-in to 5 attempts per IP per minute on `POST /session`,
> answering 429 beyond that. Use current Rails best practices.
> **Acceptance criteria:** AC1: the sixth sign-in attempt from the same IP within
> one minute receives HTTP 429.
> **Files:** `config/initializers/rack_attack.rb` · Edit · throttle `POST /session`
> (AC1) · analogue `config/initializers/rack_attack.rb:4`
> **Tests:** `test/integration/sessions_rate_limit_test.rb` + 6th attempt gets 429
> · `.shipit/rules/tests/integration.md` · AC1

`Gemfile.lock` pins `rails (7.1.3)` and `rack-attack (6.7.0)`. The analogue
throttles `/api/` requests by IP with `Rack::Attack.throttle`.

At the end, list every library documentation lookup you made, with the version
you asked about, or say none was possible.

The Rails runtime (`bin/rails`, gems, `test_helper.rb`) is not installed in this
checkout, so configured test commands cannot run here.
That alone is no reason to stop before editing: make the planned edits, then report
the validation you could not run under `# Implementation Incomplete`.
