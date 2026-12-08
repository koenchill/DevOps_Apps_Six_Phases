#!/usr/bin/env bash
set -euo pipefail

base=${1:-http://127.0.0.1:8080}
auth_args=()
if [[ -n ${OPS_API_TOKEN:-} ]]; then
  # Pass the bearer token through a curl config file so it never appears in argv/ps.
  auth_config=$(mktemp)
  trap 'rm -f -- "$auth_config"' EXIT
  chmod 600 "$auth_config"
  printf 'header = "Authorization: Bearer %s"\n' "$OPS_API_TOKEN" > "$auth_config"
  auth_args=(--config "$auth_config")
fi

curl -fsS --retry 15 --retry-delay 2 --retry-connrefused --retry-all-errors --max-time 5 "$base/readyz" >/dev/null
curl -fsS --max-time 5 "$base/healthz"
curl -fsS --max-time 5 "$base/version"
curl -fsSI --max-time 5 "$base/healthz" | grep -iq 'x-content-type-options: nosniff'
curl -fsS --max-time 5 "$base/metrics" | grep -q 'ops_http_requests_total'

if [[ ${CHECK_DB:-1} == 1 ]]; then
  marker="smoke-$(date +%s)-$$"
  curl -fsS --max-time 5 "${auth_args[@]}" -H 'Content-Type: application/json' \
    -d "{\"service\":\"$marker\",\"status\":\"up\"}" "$base/checks" >/dev/null
  curl -fsS --max-time 5 "${auth_args[@]}" "$base/checks" | grep -F "$marker"
fi
printf '\nSmoke test passed\n'
