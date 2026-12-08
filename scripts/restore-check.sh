#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

dump=${1:-artifacts/ops.dump}
test -s "$dump"

if [[ -f "${dump}.sha256" ]]; then
  sha256sum -c "${dump}.sha256"
fi

restore_db="ops_restore_$(date +%s)_$$"
docker compose exec -T db createdb -U ops "$restore_db"
trap 'docker compose exec -T db dropdb --if-exists -U ops "$restore_db"' EXIT

docker compose exec -T db pg_restore -U ops --exit-on-error -d "$restore_db" < "$dump"
row_count=$(docker compose exec -T db psql -U ops -d "$restore_db" -tAc \
  'SELECT count(*) FROM service_checks;')
[[ "$row_count" =~ ^[0-9]+$ ]]
printf 'Restore verification passed: service_checks table present with %s row(s)\n' "$row_count"
docker compose exec -T db psql -U ops -d "$restore_db" -v ON_ERROR_STOP=1 \
  -c 'SELECT id, service, status, created_at FROM service_checks ORDER BY id DESC LIMIT 5;'
