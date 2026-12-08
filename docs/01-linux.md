# Phase 1 Linux Networking Python and Git

Use an Amazon Linux 2023 EC2 sandbox you administer. Connect through your approved access path. From the repo root, locate your account, disk and system information.

```bash
id
cat /etc/os-release
uname -r
findmnt /
lsblk -f
df -hT /
bash scripts/check.sh
```

Install the lab service with a dedicated account. Use one lab host for either this systemd deployment or the Compose deployment at a time, since both default to port 8080.

```bash
id -u opsstatus >/dev/null 2>&1 || sudo useradd --system --user-group --no-create-home --shell /sbin/nologin opsstatus
sudo install -d -m 0755 /opt/ops-status/app /etc/ops-status
sudo install -m 0644 app/*.py /opt/ops-status/app/
printf 'lab=phase1\n' | sudo tee /etc/ops-status/runtime.conf >/dev/null
sudo chmod 0644 /etc/ops-status/runtime.conf
sudo install -m 0644 deploy/ops-status.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ops-status
systemctl status ops-status --no-pager
ss -lnt | grep ':8080'
CHECK_DB=0 bash scripts/smoke.sh
```

On a disposable lab host, reboot through your approved access path, reconnect, and repeat the smoke check. For the fault exercise, move the config aside, restart, and inspect the log for the failing path. Restore the file and verify recovery.

```bash
sudo mv /etc/ops-status/runtime.conf /etc/ops-status/runtime.conf.lab-disabled
sudo systemctl restart ops-status
sudo journalctl -u ops-status -n 25 --no-pager
curl -fsS --max-time 3 http://127.0.0.1:8080/healthz
```

A curl error is expected after the fault. Restore in a separate command block.

```bash
sudo mv /etc/ops-status/runtime.conf.lab-disabled /etc/ops-status/runtime.conf
sudo systemctl restart ops-status
CHECK_DB=0 bash scripts/smoke.sh
```

Record the failing path, service status, and working response. Disable the unit with `sudo systemctl disable --now ops-status` if you will reuse port 8080 in Phase 2. Tag the verified milestone `v0.1.0-linux`.
