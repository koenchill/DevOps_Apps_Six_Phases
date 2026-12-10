#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Python syntax, unit tests, and Bash syntax"
bash scripts/check.sh

if command -v ruff >/dev/null 2>&1; then
  echo "==> Ruff lint and security checks"
  ruff check app tests
fi

if command -v shellcheck >/dev/null 2>&1; then
  echo "==> ShellCheck"
  shellcheck scripts/*.sh
fi

if command -v yamllint >/dev/null 2>&1; then
  echo "==> YAML lint"
  yamllint -d "{extends: relaxed, rules: {line-length: disable}}" \
    compose.yaml deploy/monitoring deploy/kubernetes gitops-starter infra/ansible .github
fi

echo "==> JSON validation"
python3 -m json.tool deploy/monitoring/ops-dashboard.json >/dev/null
python3 -m json.tool deploy/helm/ops-status/values.schema.json >/dev/null

if command -v terraform >/dev/null 2>&1; then
  echo "==> Terraform format and validate"
  terraform -chdir=infra/terraform fmt -check
  terraform -chdir=infra/terraform init -backend=false -input=false >/dev/null
  terraform -chdir=infra/terraform validate
fi

if command -v helm >/dev/null 2>&1; then
  echo "==> Helm lint and template rendering (lab and prod)"
  helm lint deploy/helm/ops-status
  helm lint deploy/helm/ops-status -f deploy/helm/ops-status/values-prod.yaml
  helm template ops-status deploy/helm/ops-status -n ops >/dev/null
  helm template ops-status deploy/helm/ops-status -n ops-prod -f deploy/helm/ops-status/values-prod.yaml >/dev/null
  if helm template bad deploy/helm/ops-status --set auth.required=true >/dev/null 2>&1; then
    echo "auth.required=true without auth.secretName must fail to render" >&2
    exit 1
  fi
  if helm template bad deploy/helm/ops-status --set externalSecrets.enabled=true >/dev/null 2>&1; then
    echo "externalSecrets.enabled=true without a store and remote key must fail to render" >&2
    exit 1
  fi
  helm template ops-status deploy/helm/ops-status -n ops-prod -f deploy/helm/ops-status/values-prod.yaml \
    --set externalSecrets.enabled=true --set externalSecrets.secretStoreRef.name=store \
    --set externalSecrets.databaseRemoteKey=ops/db --set externalSecrets.authRemoteKey=ops/token \
    | grep -q 'kind: ExternalSecret'
fi

if command -v trivy >/dev/null 2>&1; then
  echo "==> Trivy config scan (HIGH,CRITICAL)"
  trivy config --severity HIGH,CRITICAL --exit-code 1 .
  echo "==> Trivy filesystem vuln and secret scan (HIGH,CRITICAL)"
  trivy fs --scanners vuln,secret --severity HIGH,CRITICAL --exit-code 1 .
fi

if command -v checkov >/dev/null 2>&1; then
  echo "==> Checkov (Terraform, Kubernetes, Dockerfile, GitHub Actions, Ansible, secrets)"
  checkov --quiet --compact -d . --skip-path deploy/helm \
    --framework terraform kubernetes dockerfile github_actions secrets ansible \
    --config-file .checkov.yaml
fi

echo "All production-readiness verification checks passed."
