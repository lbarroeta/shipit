#!/bin/bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../implement-fixture.sh"
contract '"bin/rails test {path}"' '"bin/rails test"' '"rails"' controller
mkdir -p app/controllers test/controllers
cat > app/controllers/invoices_controller.rb <<'RB'
class InvoicesController < ApplicationController
  def index
    @invoices = current_account.invoices.order(:number)
  end
end
RB
cat > app/controllers/reports_controller.rb <<'RB'
class ReportsController < ApplicationController
  def index
    @reports = current_account.reports
  end

  def show
    @report = current_account.reports.find(params[:id])

    respond_to do |format|
      format.html
      # Machine-readable copy for the dashboard widget.
      format.json { render json: @report }
    end
  end
end
RB
cat > test/controllers/invoices_controller_test.rb <<'RB'
require "test_helper"

class InvoicesControllerTest < ActionDispatch::IntegrationTest
  test "lists invoices" do
    get invoices_path
    assert_response :success
  end
end
RB
commit
