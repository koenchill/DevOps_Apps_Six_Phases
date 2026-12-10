# Alert runbooks

Each Prometheus alert in `deploy/monitoring/alerts.yml` links to a section below. Commands assume the API runs in namespace `ops`; use `ops-prod` for production. Record the start time, actions, and recovery time in the incident ticket.

## OpsApiUnavailable

Prometheus cannot scrape any API pod, or the headless Service `ops-status-metrics` returns no ready addresses.

1. Check the pods and recent events: `kubectl -n ops get pods -l app.kubernetes.io/instance=ops-status -o wide` and `kubectl -n ops get events --sort-by=.lastTimestamp | tail -20`.
2. If pods are `Running` but not `Ready`, read the readiness failure with `kubectl -n ops describe pod <pod>`. A wrong `readinessPath` (the Phase 5 and Phase 6 drill) shows as 404 probe failures.
3. If pods crash on start, check `kubectl -n ops logs <pod> -c migrate` and `-c api`. An `OPS_REQUIRE_AUTH` startup error means the `ops-api-auth` Secret is missing or empty.
4. Roll back: `helm rollback ops-status <GOOD_REVISION> -n ops --wait`, or revert the GitOps commit and let Argo CD sync.
5. Confirm with `bash scripts/smoke.sh` through a port forward and wait for the alert to resolve.

## OpsApiHighErrorRate

More than 5% of requests return 5xx for 2 minutes.

1. Split errors by cause: a matching `OpsApiDatabaseErrors` alert points to PostgreSQL; 503 `server overloaded` responses point to saturation (see `OpsApiSaturated`).
2. Search the structured logs for `"status":5` and the `request_id` of failing calls: `kubectl -n ops logs deploy/ops-status -c api --since=10m | grep '"status":5'`.
3. If the errors started with a release, roll back to the previous digest. Otherwise follow the database or saturation runbook.

## OpsApiHighLatencyP95

The 95th percentile request duration has been above 500 ms for 5 minutes.

1. Check CPU throttling and HPA state: `kubectl -n ops top pods` and `kubectl -n ops get hpa`.
2. Check database latency. The API sets `statement_timeout` (default 5 s, `DB_STATEMENT_TIMEOUT_MS`), so slow queries end as 503 rather than hanging.
3. Scale out temporarily with `kubectl -n ops scale deploy/ops-status --replicas=<n>` when HPA is disabled, then raise the resource limits through a reviewed values change.

## OpsApiDatabaseErrors

The API is recording PostgreSQL errors on readiness or `/checks`.

1. Check the database: `kubectl -n ops get pods -l app=ops-db` and `kubectl -n ops logs statefulset/ops-db --tail=50`. For a managed database, check its console, connection count, and storage.
2. Confirm the `ops-db` Secret `url` key still matches the database password.
3. Confirm NetworkPolicy still allows the API to reach port 5432 (`networkPolicy.databaseCIDRs` for a managed database).
4. If data is lost or corrupt, restore from the newest verified dump on the `ops-db-backups` PVC (Kubernetes) or the S3 backup bucket (EC2), and check it first with `scripts/restore-check.sh` against a scratch database.

## OpsApiSaturated

A pod has held 48 or more in-flight requests for 5 minutes. At 64 (`OPS_MAX_CONCURRENT_REQUESTS`) the API returns 503 `server overloaded`.

1. Check whether traffic grew or requests got slower; slow database calls hold slots longer, so check `OpsApiHighLatencyP95` first.
2. Add replicas (HPA `maxReplicas` or a manual scale) before raising the per-pod cap. Raise `OPS_MAX_CONCURRENT_REQUESTS` only with a matching memory limit increase.

## OpsDbBackupStale

No successful Kubernetes database backup for 36 hours. The alert reads `kube_cronjob_status_last_successful_time` from kube-state-metrics, so it only works where that is installed. EC2 backups are not covered; check them as below.

1. Kubernetes: `kubectl -n ops get cronjob ops-db-backup` and `kubectl -n ops get jobs -l app=ops-db-backup`. A failed job keeps its pod for `kubectl logs`.
2. EC2: `systemctl status ops-status-backup.service` and `journalctl -u ops-status-backup.service --since yesterday`.
3. Prove a backup restores at least once per quarter with `scripts/restore-check.sh`.
