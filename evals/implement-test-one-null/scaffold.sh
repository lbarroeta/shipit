#!/bin/bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../implement-fixture.sh"
contract 'null' '"make test"' '"rails"' model
mkdir -p app/models test/models
cat > app/models/order_line.rb <<'RB'
class OrderLine < ApplicationRecord
  belongs_to :order
  validates :quantity, presence: true
end
RB
cat > test/models/order_line_test.rb <<'RB'
require "test_helper"

class OrderLineTest < ActiveSupport::TestCase
  test "requires a quantity" do
    assert_not OrderLine.new(quantity: nil).valid?
  end
end
RB
printf 'test:\n\tbin/rails test\n' > Makefile
commit
