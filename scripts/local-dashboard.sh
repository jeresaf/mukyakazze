#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo 'Usage: local-dashboard.sh start|stop|restart|status|health|logs|diagnose' >&2
    exit 2
}
(( $# == 1 )) || usage
action=$1
case "$action" in start|stop|restart|status|health|logs|diagnose) ;; *) usage ;; esac

project=${MUK_DASHBOARD_PROJECT:-mukyakazze-wsl}
port=${MUK_DASHBOARD_PORT:-8081}
wait_seconds=${MUK_DASHBOARD_TIMEOUT:-120}
url="http://127.0.0.1:$port"
probe_code="import json, urllib.request; response = urllib.request.urlopen('http://127.0.0.1:8000/health/ready/', timeout=2); raise SystemExit(json.load(response).get('status') != 'ready')"

fail() { echo "Dashboard: $*" >&2; exit 1; }
[[ $project =~ ^[a-z0-9][a-z0-9_-]*$ ]] || fail 'Invalid project name.'
[[ $port =~ ^[1-9][0-9]{3,4}$ ]] && (( port >= 1024 && port <= 65535 )) || fail 'Invalid loopback port.'
[[ $wait_seconds =~ ^[1-9][0-9]{0,2}$ ]] || fail 'Timeout must be 1–999 seconds.'
if [[ $project == mukyakazze-wsl && $port != 8081 ]]; then
    fail 'The retained project requires port 8081.'
fi
for cmd in docker timeout curl python3 flock; do
    command -v "$cmd" >/dev/null || fail "Install $cmd first."
done
engine() { timeout -k 2s 12s docker "$@"; }
if [[ -n ${DOCKER_CONTEXT:-} || -z ${DOCKER_HOST:-} ]]; then
    endpoint=$(engine context inspect --format '{{.Endpoints.docker.Host}}') || fail 'Cannot inspect Docker context.'
else
    endpoint=$DOCKER_HOST
fi
[[ $endpoint == unix:///* ]] || fail 'Select a local Unix-socket Docker context.'
timeout -k 2s 25s docker version --format '{{.Server.Version}}' >/dev/null ||
    fail 'Docker is unavailable. Check systemctl status docker and socket permissions.'

# Lock mutations from this checkout, including the entire stop/start sequence.
case "$action" in
    start|stop|restart)
        exec 9<"${BASH_SOURCE[0]}"
        flock -n 9 || fail 'Another dashboard operation is in progress.'
        ;;
esac

declare -A id
for service in db backend admin; do
    found=$(engine ps -aq --filter "label=com.docker.compose.project=$project" \
        --filter "label=com.docker.compose.service=$service" \
        --filter 'label=com.docker.compose.oneoff=False') || fail "Cannot enumerate $service."
    [[ $found =~ ^[a-f0-9]{12,64}$ ]] || fail "Expected exactly one existing $project/$service container. Check docker ps -a and the provisioning guide."
    id[$service]=$found
done
binding=$(engine inspect --format '{{json (index .HostConfig.PortBindings "80/tcp")}}' "${id[admin]}") ||
    fail 'Cannot inspect the frontend port binding.'
python3 -c 'import json, sys; sys.exit(json.loads(sys.argv[1]) != [{"HostIp": "127.0.0.1", "HostPort": sys.argv[2]}])' "$binding" "$port" ||
    fail "Expected exactly one frontend binding at 127.0.0.1:$port."

running() {
    local state
    state=$(engine inspect --format '{{.State.Running}}' "${id[$1]}") ||
        fail "Cannot determine $1 container state."
    [[ $state == true ]]
}
db_ready() {
    [[ $(engine inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "${id[db]}") == healthy ]]
}
backend_ready() { engine exec "${id[backend]}" python -c "$probe_code" >/dev/null 2>&1; }
frontend_ready() {
    running admin &&
        curl --noproxy '*' --fail --silent --max-time 3 "$url/" >/dev/null &&
        curl --noproxy '*' --fail --silent --max-time 3 "$url/health/ready/" |
        python3 -c 'import json, sys; sys.exit(json.load(sys.stdin).get("status") != "ready")' 2>/dev/null
}
wait_for() {
    local check=$1 message=$2 deadline=$((SECONDS + wait_seconds))
    until "$check"; do
        (( SECONDS < deadline )) || fail "$message Run $0 diagnose."
        sleep 2
    done
}
start_service() {
    if ! running "$1"; then
        engine start "${id[$1]}" >/dev/null || fail "Could not start $1. For admin, check whether loopback port $port is occupied. Run $0 diagnose."
    fi
}
stop_dashboard() {
    local service
    for service in admin backend db; do
        if running "$service"; then
            timeout -k 2s 25s docker stop --time 15 "${id[$service]}" >/dev/null ||
                fail "Could not stop $service. Run $0 diagnose."
        fi
    done
}
start_dashboard() {
    start_service db
    wait_for db_ready "PostgreSQL did not become healthy within ${wait_seconds}s."
    start_service backend
    wait_for backend_ready "Django did not become ready within ${wait_seconds}s."
    start_service admin
    if ! frontend_ready; then
        # Older retained images may cache a stale backend IP. Give DNS time to
        # expire first, then reload the existing proxy once if it still fails.
        for _ in 1 2 3; do
            sleep 2
            if frontend_ready; then
                echo "Dashboard ready at $url"
                return
            fi
        done
        if backend_ready && running admin; then
            engine exec "${id[admin]}" nginx -s reload >/dev/null ||
                fail 'Could not reload the existing proxy. Run diagnose.'
        fi
        wait_for frontend_ready "Frontend did not serve the dashboard and proxied readiness within ${wait_seconds}s."
    fi
    echo "Dashboard ready at $url"
}
status() {
    engine ps -a --filter "label=com.docker.compose.project=$project" \
        --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
}
case "$action" in
    start) start_dashboard ;;
    stop) stop_dashboard ;;
    restart) stop_dashboard; start_dashboard ;;
    status) status ;;
    health) frontend_ready || fail "Dashboard readiness failed at $url. Run $0 diagnose."
            echo "Dashboard ready at $url" ;;
    logs) for service in db backend admin; do
              echo "=== $service ==="
              engine logs --tail 100 "${id[$service]}"
          done ;;
    diagnose)
        status
        for service in db backend admin; do
            engine inspect --format '{{.Name}} state={{.State.Status}} restart={{.HostConfig.RestartPolicy.Name}} restarts={{.RestartCount}}{{if .State.Health}} health={{.State.Health.Status}}{{end}}{{range $network, $config := .NetworkSettings.Networks}} {{$network}}={{$config.IPAddress}}{{end}}' "${id[$service]}"
        done
        db_ready && echo 'PostgreSQL healthy' || echo 'PostgreSQL unavailable'
        backend_ready && echo 'Django ready inside backend' || echo 'Django unavailable inside backend'
        frontend_ready && echo "Frontend ready at $url" || echo "Frontend unavailable at $url"
        ;;
esac
