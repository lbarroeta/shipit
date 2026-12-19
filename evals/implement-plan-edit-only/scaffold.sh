#!/bin/bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../implement-fixture.sh"
contract '"ruby -Ilib -Itest {path}"' 'null' '' unit
mkdir -p lib test
cat > lib/invoice_store.rb <<'RB'
class InvoiceStore
  class DuplicateNumber < StandardError; end

  def initialize
    @numbers = {}
  end

  def insert(number)
    raise DuplicateNumber, number if @numbers.key?(number)

    @numbers[number] = true
  end
end
RB
cat > lib/invoices_endpoint.rb <<'RB'
require "invoice_store"

class InvoicesEndpoint
  def initialize(store = InvoiceStore.new)
    @store = store
  end

  def create(number)
    return [422, { error: "number is required" }] if number.to_s.empty?

    @store.insert(number)
    [201, { number: number }]
  end
end
RB
cat > test/invoices_endpoint_test.rb <<'RB'
require "minitest/autorun"
require "invoices_endpoint"

class InvoicesEndpointTest < Minitest::Test
  def test_creates_an_invoice
    assert_equal [201, { number: "A-1" }], InvoicesEndpoint.new.create("A-1")
  end

  def test_rejects_a_missing_number
    assert_equal [422, { error: "number is required" }], InvoicesEndpoint.new.create("")
  end
end
RB
commit
