<div align="center">

# Ops Status API DevOps Lab

**One small Python service, taken from a single EC2 process to a GitOps-managed Kubernetes deployment in six phases.**

[![CI](https://github.com/koenchill/DevOps_Apps_Six_Phases/actions/workflows/ci.yml/badge.svg)](https://github.com/koenchill/DevOps_Apps_Six_Phases/actions/workflows/ci.yml)
[![Security checks](https://github.com/koenchill/DevOps_Apps_Six_Phases/actions/workflows/security.yml/badge.svg)](https://github.com/koenchill/DevOps_Apps_Six_Phases/actions/workflows/security.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/docker-multi--stage-2496ED?logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/kubernetes-helm-326CE5?logo=kubernetes&logoColor=white)
![Terraform](https://img.shields.io/badge/terraform-aws-844FBA?logo=terraform&logoColor=white)
![Argo CD](https://img.shields.io/badge/gitops-argo%20cd-EF7B4D?logo=argo&logoColor=white)

[Golden path](docs/golden-path.md) · [Architecture](#architecture) · [Phases](#phases) · [Start here](#start-here) · [Components](#components) · [Production readiness](#production-readiness)

</div>

## Phases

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

## Architecture

The diagrams below are GitHub-rendered Mermaid and are maintained next to the code they describe. Solid lines are runtime traffic; dotted lines are control, scrape, or configuration flows.

### 1. Runtime architecture (production target)

Lab phases run a subset of this: Phases 1 and 2 are a single process or Compose stack, Phase 4 is one EC2 host, and Phases 5 and 6 add Kubernetes, Helm, and Argo CD. The production profile (`values-prod.yaml`, `prod.tfvars.example`) is the full picture.

```mermaid
flowchart LR
    user(["Operator / Client"])

    subgraph aws["AWS account - dedicated VPC"]
        direction LR
        subgraph k8s["Kubernetes cluster (Helm chart ops-status)"]
            direction TB
            ing["Ingress<br/>TLS termination"]
            svc["Service<br/>ClusterIP :8080"]
            subgraph pods["API pods (HPA, PDB, anti-affinity)"]
                p1["ops-status<br/>/healthz /readyz<br/>/version /checks /metrics"]
                p2["ops-status"]
                p3["ops-status"]
            end
            hl["Headless Service<br/>per-pod scrape"]
            sec[("Secret files<br/>DATABASE_URL_FILE<br/>OPS_API_TOKEN_FILE")]
            ing --> svc --> pods
            pods -.- sec
            hl -.- pods
        end

        subgraph data["Data tier"]
            direction TB
            pg[("PostgreSQL 16<br/>lab: in-cluster StatefulSet<br/>prod: RDS Multi-AZ")]
            bk[("Backups<br/>PVC dumps + checksum<br/>S3 with KMS CMK")]
            pg --> bk
        end

        subgraph obs["Observability"]
            direction TB
            prom["Prometheus<br/>dns_sd on headless Service"]
            am["Alertmanager"]
            graf["Grafana<br/>authenticated"]
            prom --> am
            graf -.-> prom
        end

        subgraph net["Private connectivity"]
            vpce["VPC interface endpoints<br/>ssm / logs / kms / sts / ecr"]
            flow[("VPC Flow Logs<br/>KMS encrypted, 365d")]
        end
    end

    user -->|HTTPS| ing
    pods -->|"pooled connections<br/>sslmode=verify-full"| pg
    prom -.->|scrape /metrics| hl
    am -->|alerts| pager(["PagerDuty / Slack"])
    k8s --- vpce
    ecr(["ECR / GHCR<br/>image by digest"]) -.->|image pull| k8s

    classDef edge fill:#e8f1ff,stroke:#326ce5,color:#0b2a5b;
    classDef app fill:#e9f8ee,stroke:#2e9e5b,color:#0d3b1f;
    classDef store fill:#fff4e0,stroke:#e08a00,color:#4a2c00;
    classDef watch fill:#f4e9ff,stroke:#844fba,color:#2e1450;
    class ing,svc,hl edge;
    class p1,p2,p3 app;
    class pg,bk,sec,flow store;
    class prom,am,graf watch;
```

| Layer | Hardening applied |
| --- | --- |
| API | Bearer auth that fails closed (`OPS_REQUIRE_AUTH`), request IDs, JSON logs, concurrency cap, graceful drain on SIGTERM |
| Container | Multi-stage build, non-root UID 10001, read-only filesystem, all capabilities dropped, hash-pinned dependencies |
| Network | Default-deny NetworkPolicy, internal-only database network, private subnets with SSM and no SSH in production |
| Data | Connection pooling with timeouts, idempotent migrations under an advisory lock, verified and pruned backups |
| Observability | Per-pod scraping, availability, 5xx ratio, p95 latency, and database-error alerts, each with a runbook |

### 2. Delivery pipeline (commit to cluster)

```mermaid
flowchart LR
    dev(["Developer"]) -->|branch + PR| gh["GitHub<br/>koenchill/DevOps_Apps_Six_Phases"]

    subgraph ci["Pull request gates"]
        direction TB
        lint["ruff, bandit,<br/>shellcheck, yamllint"]
        test["unit tests (15)"]
        helm["helm lint + template<br/>lab and prod"]
        integ["Compose integration<br/>+ smoke test"]
        lint --> test --> helm --> integ
    end

    subgraph sec["Security checks"]
        direction TB
        audit["pip-audit"]
        trivyfs["Trivy fs<br/>vulns + secrets"]
        trivycfg["Trivy config<br/>IaC, Helm, Dockerfile"]
        trivyimg["Trivy image<br/>HIGH + CRITICAL"]
        audit --> trivyfs --> trivycfg --> trivyimg
    end

    subgraph rel["Release (tag v*)"]
        direction TB
        build["Build once<br/>(layer cache)"]
        scan["Scan before push"]
        push["Push to GHCR<br/>+ attestation"]
        rescan["Re-scan pulled digest"]
        build --> scan --> push --> rescan
    end

    gh --> ci
    gh --> sec
    ci -->|merge to main, tag| rel
    sec -.->|SARIF| cs[("GitHub<br/>Code Scanning")]
    rel -->|digest| gitops["GitOps repo<br/>environments/lab.yaml<br/>environments/prod.yaml"]
    gitops -->|"promotion PR"| argo["Argo CD<br/>AppProject + sync window"]
    argo ==>|sync| cluster[("Kubernetes<br/>ops-status")]
    dep["Dependabot<br/>grouped, pinned by SHA"] -.->|update PRs| gh

    classDef gate fill:#e8f1ff,stroke:#326ce5,color:#0b2a5b;
    classDef secure fill:#fdecec,stroke:#d33,color:#5a0f0f;
    classDef ship fill:#e9f8ee,stroke:#2e9e5b,color:#0d3b1f;
    class lint,test,helm,integ gate;
    class audit,trivyfs,trivycfg,trivyimg secure;
    class build,scan,push,rescan,gitops,argo ship;
```

### 3. Six-phase progression

```mermaid
flowchart LR
    p1["<b>1 Linux + Git</b><br/>systemd service<br/>on Amazon Linux"]
    p2["<b>2 Docker Compose</b><br/>API + PostgreSQL<br/>persistence + restore"]
    p3["<b>3 CI + release</b><br/>GitHub Actions, Jenkins<br/>GHCR image digest"]
    p4["<b>4 AWS staging</b><br/>Terraform + Ansible<br/>EC2, SSM, KMS"]
    p5["<b>5 Kubernetes + Helm</b><br/>rollout, failure,<br/>rollback"]
    p6["<b>6 GitOps + monitoring</b><br/>Argo CD, Prometheus,<br/>alert + Git revert"]
    p1 --> p2 --> p3 --> p4 --> p5 --> p6

    classDef a fill:#e8f1ff,stroke:#326ce5;
    classDef b fill:#e9f8ee,stroke:#2e9e5b;
    classDef c fill:#f4e9ff,stroke:#844fba;
    class p1,p2 a;
    class p3,p4 b;
    class p5,p6 c;
```

## Components

- `app/` holds the Python HTTP API, PostgreSQL operations, and Prometheus metrics.
- `scripts/` contains API checks, Compose integration, backup, restore, and cluster setup.
- `deploy/` holds systemd, Helm, PostgreSQL, and monitoring definitions.
- `infra/` holds Terraform and Ansible for a dedicated AWS lab environment.
- `gitops-starter/` provides the second repository layout and an Argo CD Application definition.

## Production readiness

Lab defaults remain enabled for Phases 1 through 6 so all documented drills continue to work. For staging and production hardening controls, production Helm values (`deploy/helm/ops-status/values-prod.yaml`), Terraform private-network defaults (`infra/terraform/prod.tfvars.example`), and live cutover prerequisites, see [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md), [SECURITY.md](SECURITY.md), and the alert [runbooks](docs/runbooks.md). Run `bash scripts/verify-all.sh` to execute the complete lint, unit test, Terraform, Helm, and Trivy verification suite locally.

Reference guides: [GitHub image publishing](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images), [Docker on Amazon Linux](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html), and [Argo CD automated sync](https://argo-cd.readthedocs.io/en/latest/user-guide/auto_sync/).
