# Phase 6 GitOps Monitoring and Recovery

Create a fresh kind cluster named ops-gitops. Use an Argo CD release compatible with the cluster. Install its official release manifest into the argocd namespace, then wait until its components are ready. From the main repository, run `bash scripts/kube-db.sh ops`. The PostgreSQL namespace and secret are prepared outside Git.

Create a second GitHub repository named devops-ops-status-gitops. Copy the contents of gitops-starter, including its .github folder. Copy deploy/helm/ops-status from the main repo into the second repo as chart/. Change application.yaml to point to this new repository. In environments/lab.yaml, set the actual GHCR repository and full sha256 digest from a successful release. Use a lowercase registry path. Give Argo CD read access if the config repo is private. For a private image, create the approved image pull secret in ops and reference its name under imagePullSecrets in the values file.

Push main in the configuration repo. With kubectl on the ops-gitops context, apply application.yaml from that repo. Then check deployment from the main repo.

```bash
kubectl -n argocd get application ops-status
kubectl -n ops rollout status deployment/ops-status --timeout=180s
bash scripts/monitoring.sh
```

In three terminals, forward the API on 18080, Prometheus on 9090, and Grafana on 3000. Use the browser on the same host for the monitoring interfaces. Grafana requires a login: user `admin`, with the password printed by `scripts/monitoring.sh` (or read it with `kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.password}' | base64 -d`). Prometheus discovers each API pod through the chart's headless Service `ops-status-metrics`, so the Targets page lists one entry per pod. Monitor Prometheus rule state in its Alerts page. This lab shows alert firing and resolution in Prometheus.

```bash
kubectl -n ops port-forward svc/ops-status 18080:8080
kubectl -n monitoring port-forward svc/prometheus 9090:9090
kubectl -n monitoring port-forward svc/grafana 3000:3000
```

Generate requests during the baseline so Grafana has rate and latency data. Leave Prometheus open and stop the API port forward before changing the deployment. In the second repo, open and merge a PR changing readinessPath from /readyz to /missing. Wait for Argo CD to reconcile and for `OpsApiUnavailable` to enter Firing (the unready pod drops out of the headless Service, so the target disappears). Follow [the runbook](runbooks.md#opsapiunavailable) to record detection and recovery. Check pod events and the readiness failure. Open and merge a revert PR against the faulty commit. Confirm the Argo app reports Healthy and Synced, the alert clears, and a fresh API port forward passes the smoke test. Record fault, detection, and recovery times.

The security workflow scans repository dependencies and secrets, configuration, and the container image. Review findings and record an approved exception if a finding is accepted in this sandbox. Require the Security checks job on main after the team agrees on severity and exceptions. The AWS lab includes public routing and the cluster is a single replica demo, so expect the scanner to identify settings that need review.

Tag the verified main repo `v1.0.0-gitops`. Retain your evidence, then delete the disposable cluster if you no longer need its data. Promote the final image digest through a PR if you want to demonstrate one more release on a running cluster.
