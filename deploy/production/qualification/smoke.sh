#!/usr/bin/env bash
# Disposable CI only; no production env files, databases, keys, or storage.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true ]] || { echo 'CI fixture only' >&2; exit 1; }
umask 077
root=$(mktemp -d)
export MUK_ADMIN_HOST=admin.example.test MUK_DB_CA_DIR="$root/ca" MUK_TLS_DIR="$root/tls" MUK_FIXTURE_DB_TLS="$root/db-tls"
# Select free ports on loopback, not the runner's standard HTTP/HTTPS ports.
export MUK_EDGE_BIND_IP=127.0.0.1 MUK_HTTP_PORT=20000-29999 MUK_HTTPS_PORT=30000-39999
export MUK_RUNTIME_ENV="$root/runtime.env" MUK_MIGRATION_ENV="$root/migration.env"
mkdir -p "$MUK_DB_CA_DIR" "$MUK_TLS_DIR" "$MUK_FIXTURE_DB_TLS"
compose=(docker compose -p mukyakazze-prod-ci -f compose.production.yaml -f deploy/production/qualification/compose.fixture.yaml --profile ops)
cleanup() {
  local status=$?
  if (( status != 0 )); then
    # Print only container status and network addresses; never environment values.
    "${compose[@]}" ps -a || true
    for service in backend admin; do
      id=$("${compose[@]}" ps -aq "$service") || continue
      if [[ -n $id ]]; then
        docker inspect --format '{{range $name,$net := .NetworkSettings.Networks}}{{$name}} {{$net.IPAddress}}{{println}}{{end}}' "$id" || true
      fi
    done
  fi
  "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$root"
}
trap cleanup EXIT
# Self-signed, disposable certificates only. The private DB key is copied to
# a postgres-owned path by the fixture entrypoint before PostgreSQL starts.
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=fixture-db -addext 'subjectAltName=DNS:fixture-db' -keyout "$MUK_FIXTURE_DB_TLS/server.key" -out "$MUK_FIXTURE_DB_TLS/server.crt" 2>/dev/null
cp "$MUK_FIXTURE_DB_TLS/server.crt" "$MUK_DB_CA_DIR/ca.crt"
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=admin.example.test -addext 'subjectAltName=DNS:admin.example.test' -keyout "$root/edge.key" -out "$root/edge.crt" 2>/dev/null
initial=$(python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" stage "$MUK_ADMIN_HOST" "$root/edge.crt" "$root/edge.key" "$root/edge.crt" --minimum-seconds 120)
python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" activate "$initial"
chmod 755 "$MUK_DB_CA_DIR"; chmod 644 "$MUK_DB_CA_DIR/ca.crt"
# The production check requires at least 16 distinct characters. A hex-only
# fixture can randomly omit one of its 16 symbols despite having ample entropy.
secret=$(openssl rand -base64 48)
mfa_key=$(openssl rand -base64 32 | tr '+/' '-_')
migration_password=$(openssl rand -hex 32)
runtime_password=$(openssl rand -hex 32)
dispatcher_password=$(openssl rand -hex 32)
backup_password=$(openssl rand -hex 32)
for value in "$secret" "$mfa_key" "$migration_password" "$runtime_password" "$dispatcher_password" "$backup_password"; do echo "::add-mask::$value"; done
for role in runtime migration; do
  if [[ $role == runtime ]]; then user=fixture_runtime; password=$runtime_password; envfile=$MUK_RUNTIME_ENV; else user=fixture_owner; password=$migration_password; envfile=$MUK_MIGRATION_ENV; fi
  printf '%s\n' "DJANGO_SECRET_KEY=$secret" MUK_MFA_MODE=enforced "MUK_MFA_KEYS=$mfa_key" POSTGRES_DB=muk_prod_fixture POSTGRES_HOST=fixture-db POSTGRES_PORT=5432 "POSTGRES_USER=$user" "POSTGRES_PASSWORD=$password" > "$envfile"
done
"${compose[@]}" config --quiet
(
  export MUK_BACKEND_IMAGE_REPOSITORY=registry.example.test/muk/backend MUK_ADMIN_IMAGE_REPOSITORY=registry.example.test/muk/admin
  export MUK_BACKEND_IMAGE_DIGEST=$(printf '%064d' 1) MUK_ADMIN_IMAGE_DIGEST=$(printf '%064d' 2)
  docker compose -f compose.production.yaml -f compose.production.images.yaml --profile ops config --format json |
    python -c 'import json,os,sys
services = json.load(sys.stdin)["services"]
for service, variable in [("backend","BACKEND"),("migrate","BACKEND"),("admin","ADMIN")]:
    entry = services[service]
    digest = os.environ["MUK_"+variable+"_IMAGE_DIGEST"]
    repository = os.environ["MUK_"+variable+"_IMAGE_REPOSITORY"]
    assert entry["image"] == repository + "@sha256:" + digest
    assert not entry.get("build") and entry["pull_policy"] == "never"'
)
"${compose[@]}" build backend admin migrate
"${compose[@]}" up -d --wait fixture-db
"${compose[@]}" run --rm migrate
# Provision a distinct runtime login and apply the explicit dedicated-database policy.
"${compose[@]}" exec -T -e FIXTURE_RUNTIME_PASSWORD="$runtime_password" -e FIXTURE_DISPATCHER_PASSWORD="$dispatcher_password" \
  -e FIXTURE_BACKUP_PASSWORD="$backup_password" fixture-db psql -v ON_ERROR_STOP=1 -U fixture_owner -d muk_prod_fixture <<'SQL'
\getenv fixture_password FIXTURE_RUNTIME_PASSWORD
CREATE ROLE fixture_runtime LOGIN PASSWORD :'fixture_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
\getenv dispatcher_password FIXTURE_DISPATCHER_PASSWORD
CREATE ROLE fixture_dispatcher LOGIN PASSWORD :'dispatcher_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
\getenv backup_password FIXTURE_BACKUP_PASSWORD
CREATE ROLE fixture_backup LOGIN PASSWORD :'backup_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
SQL
"${compose[@]}" exec -T fixture-db psql -X -v ON_ERROR_STOP=1 -U fixture_owner -d muk_prod_fixture \
  -v database_name=muk_prod_fixture -v runtime_role=fixture_runtime < deploy/production/runtime-grants.sql
for acl in dispatcher backup; do
  "${compose[@]}" exec -T fixture-db psql -X -v ON_ERROR_STOP=1 -U fixture_owner -d muk_prod_fixture \
    -v database_name=muk_prod_fixture -v runtime_role=fixture_runtime -v dispatcher_role=fixture_dispatcher \
    -v backup_role=fixture_backup < "deploy/infrastructure/$acl-grants.sql"
done
psql_role() {
  "${compose[@]}" exec -T -e "PGPASSWORD=$2" -e PGSSLMODE=verify-full -e PGSSLROOTCERT=/tmp/server.crt fixture-db \
    psql -h fixture-db -U "$1" -d muk_prod_fixture -XAt -v ON_ERROR_STOP=1
}
test "$(psql_role fixture_dispatcher "$dispatcher_password" <<'SQL'
SELECT (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid())
 AND has_table_privilege(current_user, 'editorial_renderjob', 'UPDATE')
 AND has_column_privilege(current_user, 'accounts_user', 'last_login', 'UPDATE')
 AND NOT has_column_privilege(current_user, 'accounts_user', 'password', 'UPDATE')
 AND NOT has_table_privilege(current_user, 'accounts_accountsecurity', 'SELECT')
 AND NOT has_schema_privilege(current_user, 'public', 'CREATE');
SQL
)" = t
test "$(psql_role fixture_backup "$backup_password" <<'SQL'
SELECT (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid())
 AND has_table_privilege(current_user, 'accounts_accountsecurity', 'SELECT')
 AND NOT has_table_privilege(current_user, 'editorial_renderjob', 'UPDATE')
 AND NOT has_table_privilege(current_user, 'accounts_accountsecurity', 'INSERT')
 AND NOT has_schema_privilege(current_user, 'public', 'CREATE');
SQL
)" = t
for mode in off enroll; do
  if "${compose[@]}" run --rm --no-deps -T -e MUK_MFA_MODE="$mode" backend python manage.py check > "$root/mfa-policy.log" 2>&1; then
    echo 'Production accepted a non-enforcing MFA mode' >&2
    exit 1
  fi
  grep -q 'Production requires privileged MFA and dedicated encryption keys' "$root/mfa-policy.log"
done
if "${compose[@]}" run --rm --no-deps -T -e MUK_MAGAZINE_SIMULATION=1 backend python manage.py check > "$root/simulation.log" 2>&1; then
  echo 'Production accepted the simulation flag' >&2
  exit 1
fi
grep -q 'Magazine simulation settings are forbidden in production' "$root/simulation.log"
# Use the nonroot runner as the isolated custody reader for this access-mode probe.
mkdir -m 750 "$root/custody"
preview=(run --rm --no-deps -T --user "$(id -u):$(id -g)" -e MUK_MAGAZINE_OPERATIONS=preview
  -e MUK_RENDER_ARTIFACT_ROOT=/run/muk-render-artifacts -e MUK_CUSTODY_RETENTION_DAYS=30
  -e MUK_CUSTODY_CAPACITY_MIB=1024)
"${compose[@]}" "${preview[@]}" -v "$root/custody:/run/muk-render-artifacts:ro" backend \
  python manage.py magazine_health --inventory > "$root/magazine-preview.json"
python - "$root/magazine-preview.json" <<'PY'
import json,sys
data = json.load(open(sys.argv[1]))
assert data['status'] == 'ok' and data['problems'] == [] and data['custody']['stored_bytes'] == 0
PY
if "${compose[@]}" "${preview[@]}" -v "$root/custody:/run/muk-render-artifacts:rw" backend \
    python manage.py check > "$root/magazine-writable.log" 2>&1; then
  echo 'Production accepted writable web custody' >&2
  exit 1
fi
grep -q 'The production preview custody mount must be read-only' "$root/magazine-writable.log"
"${compose[@]}" up -d --wait backend admin
"${compose[@]}" exec -T backend python manage.py magazine_health > "$root/magazine-disabled.json"
python - "$root/magazine-disabled.json" <<'PY'
import json,sys
assert json.load(open(sys.argv[1])) == {'component':'web','mode':'disabled','problems':[],'status':'disabled'}
PY
# Verify the actual trusted proxy address and the distinct backend address.
for pair in admin:172.29.73.2 backend:172.29.73.3; do
  service=${pair%%:*}; expected=${pair#*:}
  id=$("${compose[@]}" ps -q "$service")
  actual=$(docker inspect --format '{{(index .NetworkSettings.Networks "mukyakazze-prod-ci_proxy").IPAddress}}' "$id")
  [[ $actual == "$expected" ]]
done
http_mapping=$("${compose[@]}" port admin 80)
https_mapping=$("${compose[@]}" port admin 443)
[[ $http_mapping =~ ^127\.0\.0\.1:([0-9]+)$ ]]; http_port=${BASH_REMATCH[1]}
[[ $https_mapping =~ ^127\.0\.0\.1:([0-9]+)$ ]]; https_port=${BASH_REMATCH[1]}
(( http_port >= 20000 && http_port <= 29999 && https_port >= 30000 && https_port <= 39999 ))
url=https://admin.example.test
# Preserve the real URL hostname, Host header and TLS SNI while connecting to the mapped port.
edge_args=(--noproxy '*' --connect-to "admin.example.test:443:127.0.0.1:$https_port" --silent --show-error --max-time 10)
curl_args=("${edge_args[@]}" --cacert "$root/edge.crt")
for attempt in $(seq 1 30); do
  if curl "${curl_args[@]}" --fail "$url/health/ready/" > "$root/ready.json"; then break; fi
  sleep 2
done
python - "$root/ready.json" <<'PY'
import json,sys
assert json.load(open(sys.argv[1])) == {'status':'ready'}
PY
curl "${curl_args[@]}" --fail -D "$root/headers" "$url/api/v1/admin/auth/session/" > "$root/session.json"
python - "$root/headers" "$root/session.json" <<'PY'
import json,sys
headers=open(sys.argv[1]).read().lower()
assert 'strict-transport-security: max-age=31536000' in headers
assert 'content-security-policy:' in headers and 'cache-control: no-store' in headers
assert any(line.startswith('set-cookie: csrftoken=') and 'secure' in line and 'samesite=lax' in line for line in headers.splitlines())
assert json.load(open(sys.argv[2]))['user'] is None
PY
[[ $(curl "${curl_args[@]}" -o /dev/null -w '%{http_code}' "$url/api/v1/admin/events/") == 403 ]]
[[ $(curl "${curl_args[@]}" -o /dev/null -w '%{http_code}' "$url/api/v1/magazine-receipts/") == 403 ]]
[[ $(curl --noproxy '*' --connect-to "admin.example.test:80:127.0.0.1:$http_port" --silent --show-error --max-time 10 -o /dev/null -w '%{http_code}' http://admin.example.test/) == 308 ]]
# Verify forged protocol header cannot trigger an HTTPS redirect loop.
curl "${curl_args[@]}" --fail -H 'X-Forwarded-Proto: http' "$url/health/ready/" >/dev/null
# Wrong hostname must not serve the admin site, even with a valid SNI name.
wrong=$(curl "${curl_args[@]}" -H 'Host: invalid.example.test' -o /dev/null -w '%{http_code}' "$url/" 2>/dev/null || true)
[[ $wrong == 000 || $wrong == 400 || $wrong == 421 || $wrong == 444 ]]
"${compose[@]}" exec -T -e MUK_PRIVILEGE_FIXTURE=1 backend python - < deploy/production/qualification/runtime-policy.py
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=admin.example.test -addext 'subjectAltName=DNS:admin.example.test' -keyout "$root/renewed.key" -out "$root/renewed.crt" 2>/dev/null
if python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" stage "$MUK_ADMIN_HOST" "$root/renewed.crt" "$root/renewed.key" "$root/renewed.crt" --minimum-seconds 259200 > /dev/null 2>&1; then
  echo 'Certificate expiry threshold was bypassed' >&2
  exit 1
fi
test "$(readlink "$MUK_TLS_DIR/current")" = "$initial"
renewed=$(python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" stage "$MUK_ADMIN_HOST" "$root/renewed.crt" "$root/renewed.key" "$root/renewed.crt" --minimum-seconds 120)
python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" activate "$renewed"
"${compose[@]}" exec -T admin sh -ec 'nginx -t && nginx -s reload'
for attempt in $(seq 1 20); do
  if curl "${edge_args[@]}" --cacert "$root/renewed.crt" --fail "$url/health/ready/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl "${edge_args[@]}" --cacert "$root/renewed.crt" --fail "$url/health/ready/" >/dev/null
if curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null 2>&1; then
  echo 'Previous TLS generation is still serving' >&2
  exit 1
fi
"${compose[@]}" stop --timeout 30 admin backend
python3 deploy/infrastructure/tls.py "$MUK_TLS_DIR" activate "$initial"
"${compose[@]}" up -d --wait backend admin
https_mapping=$("${compose[@]}" port admin 443)
[[ $https_mapping =~ ^127\.0\.0\.1:([0-9]+)$ ]]; https_port=${BASH_REMATCH[1]}
(( https_port >= 30000 && https_port <= 39999 ))
curl_args=(--noproxy '*' --connect-to "admin.example.test:443:127.0.0.1:$https_port"
  --silent --show-error --max-time 10 --cacert "$root/edge.crt")
for attempt in $(seq 1 20); do
  if curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null
"${compose[@]}" exec -T backend python manage.py shell -c 'from accounts.models import User; from django.conf import settings; assert settings.MFA_MODE == "enforced" and User.objects.filter(email="administrator@example.test").exists()'
curl "${curl_args[@]}" --fail -D "$root/request-id.headers" -H 'X-Request-ID: synthetic-identity-not-trusted' \
  "$url/health/ready/" >/dev/null
request_id=$(awk 'tolower($1)=="x-request-id:" {sub(/\r$/, "", $2); print $2}' "$root/request-id.headers")
[[ $request_id =~ ^[a-f0-9]{32}$ ]]
backend_id=$("${compose[@]}" ps -q backend)
docker logs --tail 1000 "$backend_id" 2>/dev/null | python3 -c '
import json,sys
rows=[json.loads(line) for line in sys.stdin if line.startswith("{\"muk\":")]
assert any(row.get("muk")=="request" and row.get("request_id")==sys.argv[1] and row["operation"]=="health" for row in rows)
' "$request_id"
started=$(date +%s)
"${compose[@]}" stop --timeout 10 fixture-db
test "$(curl "${curl_args[@]}" -o /dev/null -w '%{http_code}' "$url/health/ready/")" = 503
"${compose[@]}" up -d --wait fixture-db
curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null
printf 'Synthetic database interruption and readiness recovery took %s seconds.\n' "$(($(date +%s)-started))"
started=$(date +%s)
docker kill "$backend_id" >/dev/null
"${compose[@]}" up -d --wait backend admin
for attempt in $(seq 1 20); do
  if curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl "${curl_args[@]}" --fail "$url/health/ready/" >/dev/null
printf 'Synthetic backend process failure and readiness recovery took %s seconds.\n' "$(($(date +%s)-started))"
echo 'Synthetic HTTPS, certificate rollover and rollback, expiry rejection, cold startup, PostgreSQL TLS, runtime access and magazine isolation passed.'
