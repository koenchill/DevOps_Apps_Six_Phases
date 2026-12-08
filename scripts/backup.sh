#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

output=${1:-artifacts/ops.dump}
mkdir -p "$(dirname "$output")"
temp=$(mktemp "$(dirname "$output")/.ops-dump.XXXXXX")
trap 'rm -f -- "$temp"' EXIT

docker compose exec -T db pg_dump -U ops -d ops -Fc > "$temp"
test -s "$temp"
docker compose exec -T db pg_restore --list < "$temp" >/dev/null

mv -- "$temp" "$output"
sha256sum "$output" > "${output}.sha256"
printf 'Verified backup written to %s (checksum: %s.sha256)\n' "$output" "$output"

if [[ -n ${BACKUP_S3_URI:-} ]]; then
  timestamp=$(date -u +%Y%m%dT%H%M%SZ)
  base_uri=${BACKUP_S3_URI%/}
  # Without an explicit key ID, "--sse aws:kms" silently falls back to the AWS-managed
  # aws/s3 key. Pass BACKUP_KMS_KEY_ID to pin the customer-managed key, or omit SSE
  # flags so the bucket's default CMK encryption applies.
  sse_args=()
  if [[ -n ${BACKUP_KMS_KEY_ID:-} ]]; then
    sse_args=(--sse aws:kms --sse-kms-key-id "$BACKUP_KMS_KEY_ID")
  fi
  aws s3 cp "${sse_args[@]}" "$output" "${base_uri}/ops-${timestamp}.dump"
  aws s3 cp "${sse_args[@]}" "${output}.sha256" "${base_uri}/ops-${timestamp}.dump.sha256"
  printf 'Uploaded encrypted backup to %s/ops-%s.dump\n' "$base_uri" "$timestamp"
fi
