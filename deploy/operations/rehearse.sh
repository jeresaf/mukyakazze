#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && -d ${RUNNER_TEMP:?} && ${GITHUB_RUN_ID:-} =~ ^[0-9]+$ ]]
root=$(mktemp -d "$RUNNER_TEMP/muk-ops.XXXXXXXX")
out="$RUNNER_TEMP/muk-ops-monitoring.json"
printf '{"status":"failed","commit":"%s"}\n' "$GITHUB_SHA" > "$out"
export MUK_OPS_SAMPLES_DIR="$root/samples" MUK_OPS_NOTIFICATIONS_DIR="$root/notifications"
export MUK_GRAFANA_PASSWORD_FILE="$root/password" MUK_OPS_DASHBOARD_PORT=33001
export MUK_OPS_AGENT_IMAGE='python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7'
for name in PROMETHEUS ALERTMANAGER GRAFANA; do
  recipe="deploy/operations/images/${name,,}/Dockerfile"
  read -r directive image < "$recipe"
  [[ $directive == FROM && $image =~ @sha256:[a-f0-9]{64}$ ]]
  export "MUK_${name}_IMAGE=$image"
done
compose=(docker compose -p "muk-ops-$GITHUB_RUN_ID" -f deploy/operations/compose.yaml)
cleanup() {
  "${compose[@]}" down -v --timeout 10 >/dev/null 2>&1 || true
  if [[ $root == "$RUNNER_TEMP"/muk-ops.* ]]; then sudo rm -rf -- "$root"; fi
}
trap cleanup EXIT
mkdir -m 755 "$MUK_OPS_SAMPLES_DIR" "$MUK_OPS_NOTIFICATIONS_DIR"
sudo chown 10001:10001 "$MUK_OPS_NOTIFICATIONS_DIR"
printf 'synthetic-grafana-qualification-password\n' > "$MUK_GRAFANA_PASSWORD_FILE"
chmod 444 "$MUK_GRAFANA_PASSWORD_FILE"
for image in "$MUK_OPS_AGENT_IMAGE" "$MUK_PROMETHEUS_IMAGE" "$MUK_ALERTMANAGER_IMAGE" "$MUK_GRAFANA_IMAGE"; do
  docker pull "$image" >/dev/null
done
"${compose[@]}" up -d
"${compose[@]}" exec -T prometheus promtool check config /ops/prometheus.yml
docker run --rm --pull never --network none --mount "type=bind,src=$PWD/deploy/operations,dst=/ops,readonly" \
  --entrypoint /bin/promtool "$MUK_PROMETHEUS_IMAGE" test rules /ops/alerts.test.yml
"${compose[@]}" exec -T alertmanager amtool check-config /ops/alertmanager.yml
ready=0
for _ in $(seq 1 30); do
  if curl --max-time 3 --fail --silent http://127.0.0.1:33001/api/health >/dev/null 2>&1; then ready=1; break; fi
  sleep 2
done
if [[ $ready == 0 ]]; then echo 'Loopback Grafana readiness failed.' >&2; "${compose[@]}" ps; exit 1; fi
test "$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:33001/api/search)" = 401
# Grafana's HTTP health can answer before the dashboard file is provisioned.
ready=0
for _ in $(seq 1 30); do
  if curl --max-time 3 --fail --silent --user "admin:$(cat "$MUK_GRAFANA_PASSWORD_FILE")" \
      http://127.0.0.1:33001/api/dashboards/uid/muk-ops -o "$root/dashboard.json"; then ready=1; break; fi
  sleep 2
done
if [[ $ready == 0 ]]; then echo 'Authenticated Grafana dashboard provisioning did not finish.' >&2; exit 1; fi
python3 -c 'import json,sys; assert len(json.load(open(sys.argv[1]))["dashboard"]["panels"]) >= 15' "$root/dashboard.json"
now=$(date +%s)
seed() {
  local fail=$1 current=$(date +%s)
  for source in database edge backend node magazine https backup; do
    local metrics='{}'
    case "$source" in
      magazine) metrics="{\"magazine_stale_attempts\":$fail,\"magazine_oldest_queued_seconds\":$((fail*400))}" ;;
      https) metrics='{"https_ready":1,"https_live":1,"https_certificate_seconds":1209601}' ;;
      backup) metrics="{\"backup_backup_timestamp\":$current,\"backup_restore_timestamp\":$current,\"backup_backup_valid\":1,\"backup_restore_valid\":1}" ;;
    esac
    printf '{"timestamp":%s,"metrics":%s}\n' "$current" "$metrics" > "$MUK_OPS_SAMPLES_DIR/$source.pending"
    mv "$MUK_OPS_SAMPLES_DIR/$source.pending" "$MUK_OPS_SAMPLES_DIR/$source.json"
  done
}
count() {
  sudo python3 - "$MUK_OPS_NOTIFICATIONS_DIR/alerts.jsonl" "$1" "$2" <<'PY'
import json, pathlib, sys
path = pathlib.Path(sys.argv[1])
if not path.exists():
    print(0)
else:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert all(set(row) == {'alert','severity','status','received_at'} for row in rows)
    print(sum(row['alert']==sys.argv[2] and row['status']==sys.argv[3] for row in rows))
PY
}
wait_alert() {
  for _ in $(seq 1 50); do
    if [[ $(count "$1" "$2") == 1 ]]; then return; fi
    sleep 3
  done
  return 1
}
seed 1
wait_alert stale_attempt firing
wait_alert queue_age firing
test "$(count stale_attempt firing)" = 1
seed 0
wait_alert stale_attempt resolved
wait_alert queue_age resolved
"${compose[@]}" stop agent
wait_alert monitor_silence firing
seed 0
"${compose[@]}" start agent
wait_alert monitor_silence resolved
sudo python3 deploy/operations/receiver.py "$MUK_OPS_NOTIFICATIONS_DIR" --check-heartbeat 100
"${compose[@]}" stop prometheus alertmanager
sleep 12
if sudo python3 deploy/operations/receiver.py "$MUK_OPS_NOTIFICATIONS_DIR" --check-heartbeat 10; then exit 1; fi
printf '{"status":"passed","commit":"%s","duration_seconds":%s,"dashboard_authenticated":true,"notification_firing_escalation_deduplication_resolution":true,"monitor_interruption_and_watchdog":true}\n' \
  "$GITHUB_SHA" "$(($(date +%s)-now))" > "$out"
cat "$out"
