# Phase 07E-R4 local dashboard reliability

The retained WSL dashboard is `mukyakazze-wsl` at [http://localhost:8081](http://localhost:8081). Docker inspection showed all three containers running, no automatic restart policy, a healthy database and a successful readiness response. The retained Nginx log records a refused upstream connection. The previous Compose configuration only waited for the Django container to start. Django first runs migrations and provisions application roles, leaving its HTTP socket unavailable during that interval. Docker's explicit start commands also do not evaluate Compose dependency conditions.

The previous Nginx configuration resolved `backend` on startup or reload. If Docker assigns the backend a different IP, an already-running proxy can continue to send traffic to the previous IP. Restarting Nginx after Django is listening addresses both failure modes. Historical logs establish a refused connection. They do not establish that every prior 502 or reset involved an IP change.

## Operate the retained dashboard

Run these commands in Ubuntu WSL:

```bash
cd /home/hp/Projects/mukyakazze
./scripts/local-dashboard.sh start
./scripts/local-dashboard.sh health
./scripts/local-dashboard.sh status
./scripts/local-dashboard.sh logs
./scripts/local-dashboard.sh diagnose
./scripts/local-dashboard.sh stop
```

Use `./scripts/local-dashboard.sh start` after restarting WSL or Docker. It checks the local Docker socket, starts the existing PostgreSQL container and waits for its health check, then starts Django and polls its existing database-backed readiness endpoint. Finally it starts the existing frontend and checks both the dashboard and proxied readiness. Repeating startup leaves healthy containers running. If Django is ready and the frontend still fails after a brief grace period, the command attempts one Nginx reload to support existing images with static DNS. `restart` stops the frontend, Django and PostgreSQL in order and runs the same startup checks.

Startup waits up to 120 seconds per readiness stage by default, plus the last bounded probe and the frontend grace period. Use `MUK_DASHBOARD_TIMEOUT=180 ./scripts/local-dashboard.sh start` for a slow migration. If Docker is unavailable, inspect `systemctl status docker`. If the frontend cannot bind, inspect `ss -ltn '( sport = :8081 )'` before stopping the process that owns the port. Use `diagnose` for service state, Docker restart policy, network IPs and the readiness checks. Use `logs` to inspect the last 100 lines per service and redact application data before sharing them.

From Windows PowerShell, use the repository's copy of `scripts/start-local-dashboard.ps1`. It opens the browser only after successful WSL startup.

```powershell
.\scripts\start-local-dashboard.ps1 -Distribution Ubuntu-24.04 -Repository /home/hp/Projects/mukyakazze
```

Use `wsl.exe --list --quiet` to find the installed distribution name if it differs. Docker Engine must be available in that distribution.

## Configuration and resource use

New local containers use a TCP readiness check for PostgreSQL and a Python standard-library check against Django's existing `/health/ready/` endpoint. Compose starts Nginx only after Django reports ready. Nginx uses Docker's embedded DNS with a five-second cache and a two-second connect timeout. Following backend replacement, it can resolve the new IP without a reload. During upstream connection failures it serves a temporary HTTP 503. It does not retry application requests. A request already in progress can still be interrupted.

The local restart policy is explicitly `no` so starting the daemon does not launch three services out of order or repeatedly rerun migrations on persistent configuration errors. Use the startup command for controlled recovery. Django runs without the autoreloader. The daily startup command uses the three existing containers and does not build images. Build updates on the laptop with `COMPOSE_PARALLEL_LIMIT=1`. The separate production Compose and Nginx configuration, security requirements and performance limits do not change.

## Review before updating retained containers

The startup command works with the existing retained images. The Compose health dependency and dynamic DNS take effect in newly configured containers. Recreating retained containers requires explicit review.

1. Record the retained container IDs, image IDs, actual database volume name and mount target, port binding, Compose files and environment file path. Keep configuration and credentials private. Use `docker inspect --format '{{range .Mounts}}{{println .Name .Destination}}{{end}}' mukyakazze-wsl-db-1` to verify the volume. Preserve the existing administrator and environment file.
2. Use a separate project, private synthetic environment file, unused loopback port and fresh project volume to verify the candidate. Check that the project resolves to those resources before starting it. Never use the retained environment or volume for this test.
3. Review the rollback image IDs, a current encrypted backup and its restore verification in isolation. Review the candidate's migration plan before changing the retained backend image since backend startup runs migrations. A prior app image alone cannot reverse a schema migration.
4. After review and authorization, update just the approved services with the explicit retained Compose project, environment and overrides. A proxy-only update can be scoped to `admin` with `--no-deps`. If a backend or database container must be recreated, verify the existing volume mapping first and use the documented dependency order. Verify readiness and have the administrator check login and unpublished content. Preserve the database volume and environment on rollback.

The hosted browser qualification runs the disposable cold startup, delayed dependencies, DNS interruption and reconnection, daemon restart, idempotent startup, port conflict, timeout and PostgreSQL preservation checks before running the existing browser login and navigation suite. Phase 07F remains blocked pending genuine dedicated performance qualification and the remaining release gates.
