#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

namespace=${1:-ops}
kubectl get namespace "$namespace" >/dev/null 2>&1 || kubectl create namespace "$namespace"
kubectl label namespace "$namespace" \
  pod-security.kubernetes.io/enforce=restricted \
  pod-security.kubernetes.io/audit=restricted \
  pod-security.kubernetes.io/warn=restricted \
  --overwrite >/dev/null

if ! kubectl -n "$namespace" get secret ops-db >/dev/null 2>&1; then
  password=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
  {
    printf 'password=%s\n' "$password"
    printf 'url=postgresql://ops:%s@ops-db:5432/ops\n' "$password"
  } | kubectl -n "$namespace" create secret generic ops-db --from-env-file=/dev/stdin
fi

kubectl -n "$namespace" apply -f deploy/kubernetes/postgres.yaml
kubectl -n "$namespace" apply -f deploy/kubernetes/postgres-networkpolicy.yaml
if [[ ${ENABLE_DB_BACKUP:-1} == 1 ]]; then
  kubectl -n "$namespace" apply -f deploy/kubernetes/postgres-backup-cronjob.yaml
fi
kubectl -n "$namespace" rollout status statefulset/ops-db --timeout=180s
