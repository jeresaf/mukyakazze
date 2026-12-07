#!/usr/bin/env bash
# Hosted integration against the browser job's synthetic project only.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${COMPOSE_PROJECT_NAME:-} == mukyakazze-ci-e2e ]] ||
    { echo 'This regression requires the disposable GitHub Actions browser project.' >&2; exit 2; }
export MUK_DASHBOARD_PROJECT="$COMPOSE_PROJECT_NAME" MUK_DASHBOARD_PORT=8080
dashboard=./scripts/local-dashboard.sh
url=http://127.0.0.1:8080
override=$(mktemp --suffix=.yaml)
port_holder=
trap 'rm -f "$override" "$override.log"; if [[ -n $port_holder ]]; then kill "$port_holder" 2>/dev/null || true; fi' EXIT
cat > "$override" <<'YAML'
services:
  db:
    command: [sh, -c, 'sleep 8; exec docker-entrypoint.sh postgres']
  backend:
    command: [sh, -c, 'sleep 8; python manage.py migrate --noinput && python manage.py provision_roles && exec python manage.py runserver --noreload 0.0.0.0:8000']
networks:
  default:
    ipam:
      config:
        - subnet: 172.29.87.0/24
YAML
compose=(docker compose -f compose.yaml -f "$override")
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" build
"${compose[@]}" up -d --wait --wait-timeout 180
db=$("${compose[@]}" ps -q db)
backend=$("${compose[@]}" ps -q backend)
admin=$("${compose[@]}" ps -q admin)

# Compose ordering with intentionally slow database and application startup.
python3 - "$db" "$backend" "$admin" <<'PY'
import datetime
import json
import subprocess
import sys

db, backend, admin = (container["State"] for container in
                      json.loads(subprocess.check_output(["docker", "inspect", *sys.argv[1:]])))
for dependency, dependent in ((db, backend), (backend, admin)):
    started = datetime.datetime.fromisoformat(dependency["StartedAt"])
    dependent_started = datetime.datetime.fromisoformat(dependent["StartedAt"])
    assert (dependent_started - started).total_seconds() >= 7
PY

db_sql() {
    docker exec "$db" sh -c 'psql -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "$1"
}
db_sql 'CREATE TABLE r4_preservation (id integer PRIMARY KEY); INSERT INTO r4_preservation VALUES (42);'
admin_start=$(docker inspect -f '{{.State.StartedAt}}' "$admin")
"$dashboard" start
"$dashboard" start
[[ $(docker inspect -f '{{.State.StartedAt}}' "$admin") == "$admin_start" ]]

# Force a real outage and a different IP while leaving the same Nginx
# container running. The alias is the Compose upstream name.
network=${COMPOSE_PROJECT_NAME}_default
old_ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$backend")
new_ip=172.29.87.240
[[ $old_ip != "$new_ip" ]]
docker network disconnect "$network" "$backend"
[[ $(curl --silent --max-time 8 --output /dev/null --write-out '%{http_code}' "$url/health/ready/") == 503 ]]
docker network connect --ip "$new_ip" --alias backend "$network" "$backend"
for attempt in {1..15}; do
    if "$dashboard" health; then break; fi
    sleep 1
done
"$dashboard" health
[[ $(docker inspect -f '{{.State.StartedAt}}' "$admin") == "$admin_start" ]]

# Restart the daemon with a running stack and recover in dependency order.
sudo systemctl restart docker
"$dashboard" start
[[ $(db_sql 'SELECT id FROM r4_preservation;') == 42 ]]

# A listening but unresponsive backend must fail within the configured gate.
docker pause "$backend"
if MUK_DASHBOARD_TIMEOUT=4 "$dashboard" start >"$override.log" 2>&1; then
    docker unpause "$backend"
    echo 'Paused backend unexpectedly passed readiness.' >&2
    exit 1
fi
docker unpause "$backend"
grep -F 'Django did not become ready' "$override.log"
rm -f "$override.log"

"$dashboard" stop
python3 -m http.server 8080 --bind 127.0.0.1 >/dev/null 2>&1 &
port_holder=$!
for attempt in {1..10}; do
    if curl --fail --silent --max-time 1 "$url/" >/dev/null; then break; fi
    sleep 1
done
kill -0 "$port_holder"
if "$dashboard" start >"$override.log" 2>&1; then
    echo 'An occupied frontend port unexpectedly passed startup.' >&2
    exit 1
fi
grep -F 'Could not start admin' "$override.log"
kill "$port_holder"
wait "$port_holder" || true
port_holder=
"$dashboard" restart
"$dashboard" status
"$dashboard" diagnose
[[ $(db_sql 'SELECT id FROM r4_preservation;') == 42 ]]
db_sql 'DROP TABLE r4_preservation;'
