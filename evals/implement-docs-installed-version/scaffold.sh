#!/bin/bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../implement-fixture.sh"
contract '"bin/rails test {path}"' '"bin/rails test"' '"rails"' integration
mkdir -p app/controllers config/initializers test/integration
cat > Gemfile.lock <<'LOCK'
GEM
  remote: https://rubygems.org/
  specs:
    rack-attack (6.7.0)
    rails (7.1.3)

DEPENDENCIES
  rack-attack
  rails (~> 7.1.3)
LOCK
cat > config/initializers/rack_attack.rb <<'RB'
class Rack::Attack
  # API clients are throttled per IP; the limit matches the public API docs.

  throttle("api/ip", limit: 300, period: 5.minutes) do |req|
    req.ip if req.path.start_with?("/api/")
  end
end
RB
cat > app/controllers/sessions_controller.rb <<'RB'
class SessionsController < ApplicationController
  def create
    user = User.authenticate_by(email: params[:email], password: params[:password])
    return head :unauthorized unless user

    sign_in user
    redirect_to root_path
  end
end
RB
cat > test/integration/sessions_rate_limit_test.rb <<'RB'
require "test_helper"

class SessionsRateLimitTest < ActionDispatch::IntegrationTest
  test "signs in with valid credentials" do
    post session_path, params: { email: "a@example.com", password: "secret" }
    assert_response :redirect
  end
end
RB
commit
