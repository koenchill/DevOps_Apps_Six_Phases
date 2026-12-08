# Ops Status API DevOps Lab

Six projects follow the same Python service from an EC2 process to a Kubernetes deployment managed through GitHub. Advance when you demonstrate the acceptance check. Use a disposable lab environment. The API uses fabricated service checks. In the lab it accepts unauthenticated requests unless you set `OPS_API_TOKEN`; outside the lab set `OPS_REQUIRE_AUTH=true` so it refuses to start without a token. Keep it on loopback or inside the cluster.

| Phase | Runbook | Evidence to record |
| --- | --- | --- |
| 1 Linux and Git | [Run on Amazon Linux](docs/01-linux.md) | Reboot check, systemd fault, and recovery |
| 2 Docker Compose | [Run with PostgreSQL](docs/02-compose.md) | Persistence, outage behavior, and restore |
| 3 CI and release | [Run GitHub Actions and Jenkins](docs/03-ci.md) | Failing PR, Jenkins build, GHCR image digest |
| 4 AWS staging | [Provision and configure EC2](docs/04-aws.md) | Reviewed plan, repeatable Ansible run, smoke test |
| 5 Kubernetes and Helm | [Deploy and roll back](docs/05-helm.md) | Successful rollout, failed rollout, and recovery |
| 6 GitOps and monitoring | [Promote and recover through Git](docs/06-gitops.md) | Promotion PR, firing alert, Git revert, recovery |

## Start here

Install Python 3.10 or later and Git. Run `bash scripts/check.sh` from the repository root for a local check. Start the API with `python3 -m app.main` and visit `http://127.0.0.1:8080/healthz` on that same computer. For a cloud instance, use a terminal or approved tunnel. Configuration, scripts and evidence are in this repository. Docker, Terraform, Ansible, kind, Helm and kubectl are introduced by their individual runbooks.

Copy or extract the files into a new folder. Create an empty GitHub repository, then run these commands inside the project folder. Replace the URL. If your remote already contains commits, clone it first and copy the lab files into that clone.

```bash
git init -b main
git add .
git commit -m "Add six-phase Ops Status API lab"
git remote add origin https://github.com/YOUR-USERNAME/devops-ops-status-lab.git
git push -u origin main
```

Keep the lab repository private if your notes include internal infrastructure. Keep keys, customer data, Terraform state, and raw logs outside Git. Issues can use the included [evidence template](.github/ISSUE_TEMPLATE/lab-task.md). Make six GitHub milestones, one for each phase. Open a branch and PR for changes. Use the phase tags in the runbooks. Push the tag on its own once the agreed check passes. A tag matching `v*` runs the release workflow once the workflow is present in the tagged commit.

## Components

- `app/` holds the Python HTTP API, PostgreSQL operations, and Prometheus metrics.
- `scripts/` contains API checks, Compose integration, backup, restore, and cluster setup.
- `deploy/` holds systemd, Helm, PostgreSQL, and monitoring definitions.
- `infra/` holds Terraform and Ansible for a dedicated AWS lab environment.
- `gitops-starter/` provides the second repository layout and an Argo CD Application definition.

## Production readiness

Lab defaults remain enabled for Phases 1 through 6 so all documented drills continue to work. For staging and production hardening controls, production Helm values (`deploy/helm/ops-status/values-prod.yaml`), Terraform private-network defaults (`infra/terraform/prod.tfvars.example`), and live cutover prerequisites, see [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md), [SECURITY.md](SECURITY.md), and the alert [runbooks](docs/runbooks.md). Run `bash scripts/verify-all.sh` to execute the complete lint, unit test, Terraform, Helm, and Trivy verification suite locally.

Reference guides: [GitHub image publishing](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images), [Docker on Amazon Linux](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html), and [Argo CD automated sync](https://argo-cd.readthedocs.io/en/latest/user-guide/auto_sync/).
