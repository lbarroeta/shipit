#!/bin/bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../implement-fixture.sh"
contract '"bin/rails test {path}"' '"bin/rails test"' '"rails"' controller
mkdir -p app/views/settings app/models
cat > app/views/settings/billing.html.erb <<'ERB'
<h1>Billing</h1>
<p>Next invoice: <%= @account.next_invoice_on %></p>
ERB
cat > app/models/account.rb <<'RB'
class Account < ApplicationRecord
  def plan_name
    plan.name
  end
end
RB
commit
