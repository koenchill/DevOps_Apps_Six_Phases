# Production readiness guide

This repository has been hardened from a six-phase DevOps lab into a production-ready baseline while keeping all Phase 1 through Phase 6 lab drills intact. Run `bash scripts/verify-all.sh` locally to repeat the full static, unit, IaC, Helm, and Trivy verification suite.

## Remediated gaps by layer

| Domain | Baseline gap | Production fix applied |
| --- | --- | --- |
| Application API | Unauthenticated writes, no graceful shutdown, unbounded threads, plain-text logs, single connection per request | Added optional Bearer token auth (`OPS_API_TOKEN` / `OPS_API_TOKEN_FILE`) with `hmac.compare_digest`, `SIGTERM`/`SIGINT` drain handling, `BoundedSemaphore` concurrency cap, structured JSON logging with `X-Request-ID`, security headers, `HEAD` probe support, lazy `psycopg_pool.ConnectionPool`, and schema indexes. |
| Automated tests | 4 basic endpoint tests | Expanded to 15 unit tests covering auth enforcement, drain state, query filters, error boundaries, secret file loading, headers, and database helpers. |
| Container and Compose | Unpinned base tags, single-stage build, missing `HEALTHCHECK`, flat Compose network, no log rotation | Switched to multi-stage `python:3.12.9-slim`, added `HEALTHCHECK` and OCI labels, pinned `postgres:16.8`, isolated database on an `internal: true` Compose network, enforced `read_only` + `cap_drop: [ALL]` on API, and added JSON log rotation and resource limits. |
| Systemd unit | Minimal sandboxing and no resource quotas | Added full systemd isolation (`CapabilityBoundingSet=`, kernel/device/namespace restrictions, `UMask=0077`), memory/CPU/task quotas, and `TimeoutStopSec=15`. |
| Terraform (AWS) | Local state only, `0.0.0.0/0` unrestricted egress (`AWS-0104` critical), no VPC Flow Logs (`AWS-0178`), public SSH default, no backup bucket or alarms | Added `backend.tf.example` (encrypted S3 + lockfile), KMS CMK with rotation, VPC Flow Logs, locked default SG, least-privilege SG rules with descriptions, private SSM-first defaults (`enable_public_ip = false`, `enable_ssh = false`), IMDSv2 hop limit 1, encrypted S3 backup bucket with lifecycle policy, and EC2 CloudWatch alarms. |
| Ansible | No OS patching, no Docker log rotation, no automated backups | Added `ansible.cfg`, security patching (`dnf upgrade --security` + `dnf-automatic`), hardened `/etc/docker/daemon.json`, and daily `ops-status-backup.timer` systemd unit. |
| Helm and Kubernetes | Single replica with `Recreate`, missing `PDB`/`HPA`/`NetworkPolicy`/`ServiceAccount`/`preStop`, unhardened Postgres StatefulSet (17 Trivy findings) | Added `values-prod.yaml`, `values.schema.json`, `ServiceAccount`, `RollingUpdate` (`maxUnavailable: 0`), `preStop` drain sleep, `startupProbe`, `PDB`, `HPA`, `NetworkPolicy`, `Ingress`, `ServiceMonitor`, and headless metrics Service. Hardened `postgres.yaml` with non-root read-only rootfs, resource bounds, probes, `postgres-networkpolicy.yaml`, and `postgres-backup-cronjob.yaml`. |
| Monitoring and Alerting | 35 Trivy findings, anonymous Grafana login, no Alertmanager, single alert rule | Hardened Prometheus and Grafana pods (`readOnlyRootFilesystem`, non-root, probes, resources), replaced anonymous Grafana with secret-backed admin credentials, added Alertmanager + `networkpolicy.yaml`, expanded alerts to Golden Signals (`OpsApiUnavailable` with `absent()`, error rate, p95 latency, DB errors), and expanded Grafana dashboard to 7 panels. |
| GitOps and CI/CD | Default Argo CD project, single lab overlay, no pre-push image scan, no SBOM/provenance, no scheduled security scans | Added least-privilege `AppProject`, `application-prod.yaml`, `environments/prod.yaml`, pre-push Trivy gate + SBOM/SLSA attestation in `release.yml`, weekly + push `security.yml` with SARIF uploads and `pip-audit`, `shellcheck`/`yamllint` in `ci.yml`, `dependabot.yml`, and dynamic port isolation in `Jenkinsfile`. |

## Second-pass review (December 2026)

A follow-up review found gaps that the first pass left open. All are closed in this revision; lab drills for Phases 1 through 6 are unchanged.

| Severity | Area | Gap found | Fix applied |
| --- | --- | --- | --- |
| High | Terraform | Production host had no internet route and no interface VPC endpoints, so SSM Session Manager, CloudWatch, and image pulls could not work | Added interface endpoints (`ssm`, `ssmmessages`, `ec2messages`, `logs`, `monitoring`, `kms`, `sts`, optional `ecr.api`/`ecr.dkr`) with a dedicated endpoint security group and ECR read-only access |
| High | Terraform | `prod.tfvars.example` listed the VPC CIDR in `https_egress_cidrs`, duplicating an existing rule and failing `apply` | Set it to `[]` and added a validation that rejects the duplicate |
| High | App / Ansible / Helm | Authentication failed open: production could run with an empty token | Added `OPS_REQUIRE_AUTH` (API refuses to start without a token and returns 401 if one is missing); set by Ansible outside the lab and by `auth.required` in Helm, which fails to render without a token Secret |
| High | Kubernetes | Backup CronJob wrote dumps to an `emptyDir`, so every backup was discarded when its pod finished | Backups now go to the `ops-db-backups` PVC, use an atomic `.partial` rename, and prune after 7 days; `kube-db.sh` applies the CronJob |
| High | Monitoring | Prometheus scraped the ClusterIP Service, load-balancing across replicas, so counters jumped between pods and `rate()` saw false resets; the ServiceMonitor matched both Services, scraping each pod twice | Prometheus uses `dns_sd_configs` on the headless Service (now on by default); the ServiceMonitor selects one Service by `app.kubernetes.io/component` |
| High | Helm | Production NetworkPolicy allowed egress only to in-cluster PostgreSQL, blocking the recommended managed database | Added `networkPolicy.databaseCIDRs` ipBlock egress |
| High | CI/CD | Jenkins `sh` steps used `set -o pipefail`, which `/bin/sh` (dash) rejects on Debian/Ubuntu agents | Steps start with a bash shebang; added a Trivy stage |
| Medium | CI/CD | Release scanned one build and pushed a second, different build | Release builds once into a GitHub Actions layer cache, scans it, pushes from the same cache, then re-scans the pulled digest; image name is lowercased for GHCR |
| Medium | Supply chain | Python dependencies and GitHub Actions were pinned by mutable version/tag only | `requirements.txt` now pins every package, including `typing-extensions`, with SHA-256 hashes (`pip --require-hashes`); every action is pinned to a commit SHA |
| Medium | Backups (EC2) | `aws s3 cp --sse aws:kms` without a key ID uses the AWS-managed `aws/s3` key instead of the CMK | `backup.sh` passes `BACKUP_KMS_KEY_ID` or relies on bucket default; bucket policy denies uploads with any other key or non-KMS encryption |
| Medium | App | Shutdown stopped accepting connections but did not wait for in-flight requests | API waits up to `OPS_SHUTDOWN_TIMEOUT_SECONDS` for in-flight requests and logs any it abandons |
| Medium | Secrets | Database URL, API token, Grafana and PostgreSQL passwords were injected as environment variables | All are mounted as read-only files (`*_FILE` variables) |
| Medium | Monitoring | Prometheus `--web.enable-lifecycle` exposed unauthenticated reload/shutdown endpoints; alerts linked to unrelated docs | Flag removed; added `docs/runbooks.md` with one section per alert, plus an `OpsApiSaturated` alert |
| Medium | Compliance | Flow log retention defaulted to 90 days | Default 365 days; staging/prod validation enforces at least 365 (OMB M-21-31); optional S3 server access logging to a central bucket |
| Medium | Ansible | Production disables SSH but only an SSH inventory existed; only GHCR images were accepted | Added `inventory-ssm.ini.example` (`amazon.aws.aws_ssm`), ECR image support with the credential helper, and overridable Compose download URL for private mirrors |
| Low | Helm | Values schema checked five keys, so typos passed silently | Strict schema (`additionalProperties: false`) covering every value |
| Low | Hardening | Remaining small items | systemd syscall filtering and `ProtectProc`; smoke test keeps the token out of `ps`; Argo CD production sync window; Dockerfile health check honours `OPS_PORT`; Checkov added to `verify-all.sh` with documented risk acceptances in `.checkov.yaml` |

## Switching from lab defaults to production

Lab defaults remain active in `values.yaml` and `infra/terraform/lab.tfvars.example` so Phases 1 through 6 continue to work without breaking documented fault drills. Use these production overrides when deploying to staging or production:

1. Provision AWS infrastructure with `infra/terraform/backend.tf` (copied from `backend.tf.example`) and `prod.tfvars` (copied from `prod.tfvars.example`), keeping `enable_public_ip = false` and `enable_ssh = false`.
2. Run Ansible through `infra/ansible/inventory-ssm.ini.example` (SSM, no SSH) with `ops_environment_override=prod`, a >=24 character `ops_api_token`, and `backup_s3_uri_override` from the Terraform output.
3. Deploy to Kubernetes with `helm upgrade --install ops-status deploy/helm/ops-status -n ops-prod --create-namespace -f deploy/helm/ops-status/values-prod.yaml` after creating the `ops-db` and `ops-api-auth` secrets and setting `networkPolicy.databaseCIDRs` to your database subnets.
4. Configure Argo CD using `gitops-starter/appproject.yaml` and `gitops-starter/application-prod.yaml` pointing to your GitOps repository and immutable `sha256` image digest.

## Remaining environment-specific prerequisites before live traffic

Some production controls depend on your target cloud account and cluster platform rather than repository code. Complete these items before serving live production traffic:

- Replace the single-node in-cluster PostgreSQL StatefulSet with a managed Multi-AZ database (such as Amazon RDS for PostgreSQL or CloudNativePG) with automated point-in-time recovery and TLS (`?sslmode=verify-full` in `DATABASE_URL`).
- Back Kubernetes secrets (`ops-db`, `ops-api-auth`, `grafana-admin`) with External Secrets Operator and AWS Secrets Manager or Vault rather than manual `kubectl create secret`. The Helm chart can now create the `ops-db` and `ops-api-auth` Secrets for you (`externalSecrets.enabled=true`, with `secretStoreRef` and the remote keys); install the operator and a store first. `grafana-admin` is still manual.
- Mirror third-party container images (`postgres:16.8`, `prometheus`, `alertmanager`, `grafana`) into your private container registry (the API base image in the `Dockerfile` is already pinned by digest) and reference them by digest to eliminate external registry risk (`KSV-0125`).
- Provision TLS certificates (for example via `cert-manager` and an internal or WAF-protected Ingress controller) and configure Alertmanager receivers (`deploy/monitoring/alertmanager.yml`) to route `page`/`critical` alerts to PagerDuty or Opsgenie.
- Enable centralized log shipping (Fluent Bit or CloudWatch agent) for structured JSON application logs and route S3 bucket access logs to your organization's security logging bucket (`AWS-0089`).
- Give Prometheus, Alertmanager, and Grafana persistent volumes (or use kube-prometheus-stack) so metrics history and silences survive restarts; the lab manifests use `emptyDir`.
- Copy in-cluster backups off the cluster (or rely on managed-database point-in-time recovery) The `OpsDbBackupStale` alert covers Kubernetes backups once kube-state-metrics is installed; EC2 backups still need the manual check in `docs/runbooks.md`.
- Budget for the interface VPC endpoints (about nine endpoints in one Availability Zone) or share them from a central networking VPC.
