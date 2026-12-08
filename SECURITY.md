# Security policy

## Supported security posture

The Ops Status API supports two operating profiles. Lab mode runs on loopback or inside a disposable kind cluster with optional unauthenticated writes for local drills. Production mode sets `OPS_REQUIRE_AUTH=true`, so the API refuses to start without a bearer token and rejects unauthenticated writes; it also requires TLS termination at an ingress or load balancer, network isolation, and immutable digest-pinned container images.

## Secret management rules

Never commit `.env` files, database dumps, Terraform state, Ansible vaults in plaintext, or API tokens to Git. Pass secrets at runtime through Kubernetes Secrets (backed by External Secrets Operator or AWS Secrets Manager in production), Ansible Vault, or mounted secret files. The Helm chart, PostgreSQL manifests, and Grafana mount every secret as a read-only file (`DATABASE_URL_FILE`, `OPS_API_TOKEN_FILE`, `POSTGRES_PASSWORD_FILE`, `GF_SECURITY_ADMIN_PASSWORD__FILE`) instead of environment variables.

## Runtime hardening controls

The API container runs as non-root UID/GID `10001` with a read-only root filesystem, all Linux capabilities dropped, `allowPrivilegeEscalation: false`, and the `RuntimeDefault` seccomp profile. The server adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`, and `Referrer-Policy: no-referrer` to every response.

On AWS, Terraform configures IMDSv2 with hop limit 1 so containers on the host cannot query instance metadata. SSH and public IP assignment default to disabled so production hosts are managed privately through AWS Systems Manager Session Manager.

## Automated security scanning

The `.github/workflows/security.yml` workflow scans dependencies (`pip-audit` and Trivy), secrets, IaC/Kubernetes/Helm configurations, and container images on every push to `main`, every pull request, and a weekly Monday schedule. Release builds fail if Trivy finds fixable `HIGH` or `CRITICAL` vulnerabilities before pushing to GHCR, and successful releases publish SBOM and SLSA build provenance attestations.

## Supply chain controls

Python dependencies install with `pip --require-hashes`, and every GitHub Action is pinned to a full commit SHA with the version tag as a comment. When Dependabot proposes an update, regenerate the hashes in `requirements.txt` and confirm the new action SHA matches the upstream release tag before merging.

## Reporting vulnerabilities

Do not open a public GitHub issue for suspected security vulnerabilities. Report findings privately to the platform security team through your organization's security disclosure channel with reproduction steps and affected commit or image digest.
