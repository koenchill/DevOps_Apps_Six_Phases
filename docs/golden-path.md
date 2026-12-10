# Golden path

The shortest supported route from a code change to production. Each step names the command and the files it owns. File paths are referenced by CI, Helm, Argo CD and the runbooks, so the tree stays as is; this page is the map.

| Step | Goal | Command | Owns |
| --- | --- | --- | --- |
| 1. Change | Edit the service | `make check` | `app/`, `tests/` |
| 2. Lint | Style and security rules | `make lint` | `pyproject.toml`, `.checkov.yaml` |
| 3. Run | Try it locally | `make run` / `make migrate` | `app/main.py`, `app/db.py`, `.env.example` |
| 4. Integrate | API + PostgreSQL in Compose | `make integration` | `compose.yaml`, `scripts/integration.sh`, `scripts/smoke.sh` |
| 5. Package | Hardened image | `make build` | `Dockerfile`, `requirements.txt`, `.dockerignore` |
| 6. Render | Kubernetes manifests | `make helm-lint` | `deploy/helm/ops-status/` |
| 7. Verify | Everything before a PR | `make verify` | `scripts/verify-all.sh` |
| 8. Merge | PR gates and scans | CI | `.github/workflows/ci.yml`, `security.yml`, `Jenkinsfile` |
| 9. Release | Tag `v*`: build, scan, push, attest | CI | `.github/workflows/release.yml` |
| 10. Promote | PR the image digest into the GitOps repo | Git | `gitops-starter/environments/{lab,prod}.yaml` |
| 11. Operate | Alerts, runbooks, backups | Argo CD, Prometheus | `deploy/monitoring/`, `docs/runbooks.md`, `scripts/backup.sh`, `scripts/restore-check.sh` |

## Infrastructure (once per environment)

1. `infra/terraform/`: copy `backend.tf.example` and `prod.tfvars.example`, then plan and apply.
2. `infra/ansible/`: configure the EC2 host (`inventory-ssm.ini.example` for production).
3. `deploy/kubernetes/`, `deploy/helm/ops-status/values-prod.yaml`: cluster workloads.

## Go-live gate

Before live traffic, complete every item under "Remaining environment-specific prerequisites" in [PRODUCTION_READINESS.md](../PRODUCTION_READINESS.md). Those depend on your cloud account and cluster, not on this repository. At minimum, confirm that:

- [ ] `make verify` passes on the release commit
- [ ] The image is referenced by `sha256` digest and was scanned before push
- [ ] `OPS_REQUIRE_AUTH=true` and the token comes from a secret manager
- [ ] `DATABASE_URL` uses `sslmode=verify-full` against a managed, backed-up database
- [ ] Alertmanager routes `page` and `critical` alerts to a real receiver
- [ ] A restore from backup has been tested (`scripts/restore-check.sh`)

Phase drills: [1 Linux](01-linux.md) · [2 Compose](02-compose.md) · [3 CI](03-ci.md) · [4 AWS](04-aws.md) · [5 Helm](05-helm.md) · [6 GitOps](06-gitops.md)
