#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -z ${OPS_IMAGE:-} ]]; then
  docker build -t ops-status:local .
fi
docker compose up -d
