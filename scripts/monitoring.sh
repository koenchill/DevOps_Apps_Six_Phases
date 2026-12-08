#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../deploy/monitoring"

kubectl get namespace monitoring >/dev/null 2>&1 || kubectl create namespace monitoring
kubectl label namespace monitoring \
  pod-security.kubernetes.io/enforce=restricted \
  pod-security.kubernetes.io/audit=restricted \
  pod-security.kubernetes.io/warn=restricted \
  --overwrite >/dev/null

if ! kubectl -n monitoring get secret grafana-admin >/dev/null 2>&1; then
  grafana_password=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')
  {
    printf 'username=admin\n'
    printf 'password=%s\n' "$grafana_password"
  } | kubectl -n monitoring create secret generic grafana-admin --from-env-file=/dev/stdin
  printf 'Created monitoring/grafana-admin secret. Retrieve password with:\n'
  printf '  kubectl -n monitoring get secret grafana-admin -o jsonpath="{.data.password}" | base64 -d; echo\n'
fi

apply_config() {
  kubectl -n monitoring create configmap "$@" --dry-run=client -o yaml | kubectl apply -f -
}

apply_config prometheus-config --from-file=prometheus.yml --from-file=alerts.yml
apply_config alertmanager-config --from-file=alertmanager.yml
apply_config grafana-source --from-file=grafana-source.yml
apply_config grafana-provider --from-file=grafana-provider.yml
apply_config grafana-dashboard --from-file=ops-dashboard.json

kubectl -n monitoring apply -f components.yaml
kubectl -n monitoring apply -f networkpolicy.yaml
kubectl -n monitoring rollout restart deployment/prometheus deployment/alertmanager deployment/grafana
kubectl -n monitoring rollout status deployment/prometheus --timeout=180s
kubectl -n monitoring rollout status deployment/alertmanager --timeout=180s
kubectl -n monitoring rollout status deployment/grafana --timeout=180s
