#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-$(python3 -c 'import secrets; print(secrets.token_hex(24))')}
export OPS_HOST_PORT=${OPS_HOST_PORT:-18080}
export COMPOSE_PROJECT_NAME="ops-ci-$$"
export OPS_IMAGE=${OPS_IMAGE:-ops-ci:$$}
image_built=false
cleanup() {
  status=$?
  if (( status != 0 )); then docker compose logs --no-color || true; fi
  docker compose down -v --remove-orphans || true
  if "$image_built"; then docker image rm "$OPS_IMAGE" || true; fi
}
trap cleanup EXIT
if [[ $OPS_IMAGE == "ops-ci:$$" ]]; then
  docker build -t "$OPS_IMAGE" .
  image_built=true
fi
docker compose up -d --wait --wait-timeout 120
bash scripts/smoke.sh "http://127.0.0.1:$OPS_HOST_PORT"
