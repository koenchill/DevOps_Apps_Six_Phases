# Phase 2 Bash Docker and PostgreSQL

Use a host with Docker and the Compose v2 plugin. If the systemd lab is running on the same host, stop that service or set a different API port in your ignored .env file. Docker must be accessible to the operator running the scripts.

```bash
umask 077
test -e .env || cp .env.example .env
```

Edit .env. Use a random alphanumeric lab password and save it for the life of this volume. Omit any previously exported POSTGRES_PASSWORD in your shell unless you intend to override the file. Compose binds the API only to loopback and keeps PostgreSQL on the project network.

```bash
bash scripts/compose-up.sh
docker compose ps
bash scripts/smoke.sh
docker compose up -d --force-recreate
curl -fsS http://127.0.0.1:8080/checks
bash scripts/backup.sh
bash scripts/restore-check.sh
```

Verify a known record is present after recreation and in the restore output. If you set a different host port, substitute it in the commands and pass the full URL to the smoke script. The restore script uses a separate database on the lab PostgreSQL server and removes it after the check.

For the outage drill, run `docker compose stop db`, then use `curl -i` against /healthz and /readyz. Expect HTTP 200 for liveness and HTTP 503 for readiness. Run `docker compose start db`, then repeat the smoke check. Use `docker compose down` to stop the lab and retain the volume. Tag verified work `v0.2.0-compose`.
