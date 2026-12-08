# Phase 5 Deploy and Roll Back with Helm

Use Docker, kind, kubectl and Helm. Create a new kind cluster to isolate this exercise. The included PostgreSQL StatefulSet uses the cluster's default persistent volume provisioner. Use it for disposable lab data.

```bash
kind create cluster --name ops-helm
kubectl config current-context
docker build -t ops-status:local .
kind load docker-image ops-status:local --name ops-helm
bash scripts/kube-db.sh ops
helm lint deploy/helm/ops-status
helm upgrade --install ops-status deploy/helm/ops-status -n ops --wait --timeout 3m
kubectl -n ops get deploy,pods,svc,pvc
kubectl -n ops port-forward svc/ops-status 18080:8080
```

From a second terminal run `bash scripts/smoke.sh http://127.0.0.1:18080`. Record one known check. Delete only an API pod picked from `kubectl -n ops get pods -l app.kubernetes.io/instance=ops-status`. Once the replacement is ready, restart port forwarding if needed and verify the same check still exists.

Stop port forwarding before the fault exercise. Save the last good revision from `helm history ops-status -n ops`. The following upgrade should time out. The chart uses one replica and the Recreate strategy to make failures visible in the lab.

```bash
helm upgrade ops-status deploy/helm/ops-status -n ops --set readinessPath=/missing --wait --timeout 90s
kubectl -n ops describe pods -l app.kubernetes.io/instance=ops-status
kubectl -n ops get events --sort-by=.lastTimestamp
helm history ops-status -n ops
```

Run `helm rollback ops-status GOOD_REVISION -n ops --wait` with the recorded revision. Restart port forwarding and verify the API and known data. Tag `v0.5.0-helm`. Delete the kind cluster only when you have finished reading the lab evidence.
