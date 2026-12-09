#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $(id -u) != 0 ]]
umask 077
root="${RUNNER_TEMP:?}/muk-06g"
mkdir "$root"
mkdir "$root"/{archive,custody,scratch,evidence}
chmod 750 "$root/custody"
# Keep the parent private while preserving readable source modes in the build
# context. Docker copies these files to an image that runs as UID 10001.
(umask 022; git archive HEAD | tar -x -C "$root/archive")
test -r "$root/archive/backend/manage.py"
git archive HEAD | docker build -f deploy/renderer/Dockerfile -t muk-06g-renderer -
export MUK_06G_IMAGE=$(docker image inspect --format '{{.Id}}' muk-06g-renderer)
export COMPOSE_PROJECT_NAME=muk-06g-ci
export DJANGO_DEBUG=1
export DJANGO_SECRET_KEY=$(openssl rand -hex 48)
export DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend
export MUK_MAGAZINE_SIMULATION=1
export POSTGRES_DB=muk_06g_ci POSTGRES_USER=muk_06g_fixture POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5547
if [[ ${MUK_QUALIFY_OPERATIONAL_MAGAZINE:-0} == 1 ]]; then
    export POSTGRES_DB=phase09c_ci POSTGRES_USER=phase09c_ci
fi
export POSTGRES_PASSWORD=$(openssl rand -hex 32)
export MUK_06G_PASSWORD=$(openssl rand -hex 32)
export MUK_06G_FIXTURES="$root/evidence"
export MUK_06G_MFA_FIXTURES="$root/authentication.json"
export MUK_MFA_MODE=enforced
export MUK_MFA_KEYS=$(openssl rand -base64 32 | tr '+/' '-_')
export MUK_RENDER_ARTIFACT_ROOT="$root/custody" MUK_RENDER_ARTIFACT_DIR="$root/custody"
export MUK_RENDER_ARTIFACT_GID=$(id -g)
export MUK_RENDER_SCRATCH="$root/scratch" MUK_RENDER_RUNNER=hosted-phase-06g
export MUK_CUSTODY_RETENTION_DAYS=30
for secret in "$POSTGRES_PASSWORD" "$DJANGO_SECRET_KEY" "$MUK_06G_PASSWORD" "$MUK_MFA_KEYS"; do
    echo "::add-mask::$secret"
done
compose_root="$root/archive"
printf '%s\n' "DJANGO_DEBUG=1" "DJANGO_SECRET_KEY=$DJANGO_SECRET_KEY" "DJANGO_ALLOWED_HOSTS=$DJANGO_ALLOWED_HOSTS" \
    "POSTGRES_DB=$POSTGRES_DB" "POSTGRES_USER=$POSTGRES_USER" "POSTGRES_PASSWORD=$POSTGRES_PASSWORD" \
    "MUK_MAGAZINE_SIMULATION=1" "MUK_CUSTODY_RETENTION_DAYS=30" \
    "MUK_MFA_MODE=$MUK_MFA_MODE" "MUK_MFA_KEYS=$MUK_MFA_KEYS" > "$compose_root/.env"
cat > "$root/qualification.yaml" <<'EOF'
services:
  db:
    ports: ['127.0.0.1:5547:5432']
  backend:
    environment:
      POSTGRES_HOST: db
      POSTGRES_PORT: '5432'
    healthcheck:
      test: [CMD, python, -c, "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready/', timeout=2)"]
      interval: 3s
      timeout: 3s
      retries: 20
  admin:
    depends_on:
      backend:
        condition: service_healthy
EOF
compose=(docker compose --project-directory "$compose_root" --env-file "$compose_root/.env" -f "$compose_root/compose.yaml"
         -f "$compose_root/compose.render-gateway.yaml" -f "$root/qualification.yaml")
dispatcher=''
cleanup() {
    local result=$?
    if ((result != 0)); then
        "${compose[@]}" ps -a || true
        "${compose[@]}" logs --no-color --tail 35 backend admin || true
        if [[ -f $root/dispatcher.log ]]; then tail -n 35 "$root/dispatcher.log"; fi
    fi
    if [[ -n $dispatcher ]]; then
        kill "$dispatcher" 2>/dev/null || true
        wait "$dispatcher" 2>/dev/null || true
    fi
    "${compose[@]}" down --volumes --remove-orphans
}
trap cleanup EXIT
"${compose[@]}" up --build -d
echo "Admin browser port: $( "${compose[@]}" port admin 80 )"
for attempt in $(seq 1 25); do
    if curl --noproxy '*' --fail --silent --max-time 3 http://127.0.0.1:8080/health/ready/ >/dev/null; then break; fi
    sleep 2
done
curl --noproxy '*' --fail --silent --show-error --max-time 3 http://127.0.0.1:8080/health/ready/ >/dev/null
web=$("${compose[@]}" ps -q backend)
test "$(docker inspect --format '{{.HostConfig.Privileged}} {{range .Mounts}}{{if eq .Destination "/run/muk-render-artifacts"}}{{.RW}}{{end}}{{end}}' "$web")" = 'false false'
"${compose[@]}" exec -T backend sh -ec 'test ! -e /var/run/docker.sock && ! command -v docker && test ! -w /run/muk-render-artifacts'
python backend/qualification_magazine.py fixtures "$MUK_06G_FIXTURES"
python -u backend/manage.py render_gateway run --watch --image-id "$MUK_06G_IMAGE" > "$root/dispatcher.log" 2>&1 &
dispatcher=$!
if ! (cd apps/admin-web && npx playwright test --config qualification.config.ts --reporter=list); then
    if [[ -f $MUK_06G_FIXTURES/dispatcher-input.zip && -f $MUK_06G_FIXTURES/dispatcher-input.sha256 ]]; then
        echo 'Reproduce the browser-approved synthetic bundle offline for page-fit diagnostics'
        timeout 45 python backend/export_magazine.py "$MUK_06G_FIXTURES/dispatcher-input.zip" "$root/diagnostic-export" \
            --bundle-sha256 "$(cat "$MUK_06G_FIXTURES/dispatcher-input.sha256")" --publication-candidate || true
    fi
    exit 1
fi
python backend/qualification_magazine.py verify "$MUK_06G_FIXTURES"
kill "$dispatcher"
wait "$dispatcher" || true
dispatcher=''
export MUK_06G_PG_CONTAINER=$("${compose[@]}" ps -q db)
mkdir "$root/bin"
for tool in pg_dump pg_restore; do
    printf '#!/bin/sh\nexec docker exec -i -e PGDATABASE="$PGDATABASE" "$MUK_06G_PG_CONTAINER" %s -U "$PGUSER" "$@"\n' "$tool" > "$root/bin/$tool"
    chmod 700 "$root/bin/$tool"
done
export PATH="$root/bin:$PATH"
if [[ ${MUK_QUALIFY_OPERATIONAL_MAGAZINE:-0} == 1 ]]; then
    bash scripts/qualify-operational-magazine.sh "$root"
    exit
fi
python backend/qualification_magazine.py recovery "$MUK_06G_FIXTURES"
PYTHONPATH=backend:backend/tests python backend/qualification_visual.py "$MUK_06G_FIXTURES"
