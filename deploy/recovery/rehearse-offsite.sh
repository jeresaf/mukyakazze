#!/usr/bin/env bash
# Disposable object store and two independent PostgreSQL containers only.
set -Eeuo pipefail
trap 'printf "Synthetic recovery step failed at line %s.\n" "$LINENO" >&2' ERR
[[ ${GITHUB_ACTIONS:-} == true && ${GITHUB_RUN_ID:-} =~ ^[0-9]+$ && -d ${RUNNER_TEMP:?} ]]
[[ ${MUK_DR_SOURCE:?} =~ ^[a-f0-9]{64}$ && ${MUK_DR_TARGET:?} =~ ^[a-f0-9]{64}$ && $MUK_DR_SOURCE != "$MUK_DR_TARGET" ]]
umask 077
work=$(mktemp -d "$RUNNER_TEMP/muk-07d-offsite.XXXXXXXX")
out="$RUNNER_TEMP/muk-07d-storage.json"
started=$(date +%s)
printf '{"status":"failed","source_commit":"%s"}\n' "$GITHUB_SHA" > "$out"
store=
cleanup() {
    if [[ $store =~ ^[a-f0-9]{64}$ ]]; then docker rm -f -v "$store" >/dev/null 2>&1 || true; fi
    if [[ $work == "$RUNNER_TEMP"/muk-07d-offsite.* ]]; then rm -rf -- "$work"; fi
}
trap cleanup EXIT
mkdir -m 700 "$work/catalogue" "$work/staging" "$work/recovery" "$work/bin"
export WORK="$work"
python3 - <<'PY'
import json, os, pathlib, secrets
root=pathlib.Path(os.environ['WORK'])
rows=[]
for name, permissions in {'owner':['Admin','Read','Write','List','Tagging'],
        'backup':['Read:muk-07d-retained','Write:muk-07d-retained','List:muk-07d-retained'],
        'recovery':['Read:muk-07d-retained','List:muk-07d-retained','ReadAcp:muk-07d-retained'], 'app':['Read:unused']}.items():
    secret=secrets.token_hex(24)
    (root/(name+'.secret')).write_text(secret)
    rows.append(dict(name=name,credentials=[dict(accessKey='fixture-'+name,secretKey=secret)],actions=permissions))
(root/'identities.json').write_text(json.dumps({'identities':rows}))
(root/'release.json').write_text(json.dumps({'source_commit':os.environ['GITHUB_SHA'],
    'images':{role:'sha256:'+str(i)*64 for i,role in enumerate(('backend','admin','dispatcher','renderer'),1)}}))
PY
# The host parent is private. The container only sees the single bound file.
chmod 444 "$work/identities.json"
store=$(docker run --detach --name "muk-07d-s3-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" --publish 127.0.0.1::8333 \
    --mount "type=bind,src=$work/identities.json,dst=/etc/fixture-identity.json,readonly" \
    chrislusf/seaweedfs:4.25@sha256:c42a5268ca13fcb65e0fae925886b107f4bf294d8db15e1be5509d55104eb509 \
    server -dir=/data -ip.bind=0.0.0.0 -s3 -s3.config=/etc/fixture-identity.json \
    -volume.max=8 -master.volumeSizeLimitMB=128)
mapping=$(docker port "$store" 8333/tcp)
[[ $mapping =~ ^127\.0\.0\.1:[0-9]+$ ]]
export MUK_OBJECT_ENDPOINT="http://$mapping" AWS_EC2_METADATA_DISABLED=true AWS_DEFAULT_REGION=us-east-1
export AWS_CONFIG_FILE="$work/aws.conf" AWS_SHARED_CREDENTIALS_FILE="$work/aws.creds"
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
export AWS_MAX_ATTEMPTS=2
printf '[default]\ns3 =\n    addressing_style = path\n' > "$AWS_CONFIG_FILE"
unset AWS_SESSION_TOKEN AWS_PROFILE
bucket=muk-07d-retained
principal() {
    export AWS_ACCESS_KEY_ID="fixture-$1" AWS_SECRET_ACCESS_KEY="$(cat "$work/$1.secret")"
}
s3() { aws --no-cli-pager --cli-connect-timeout 3 --cli-read-timeout 10 --endpoint-url "$MUK_OBJECT_ENDPOINT" s3api "$@"; }
principal owner
ready=0
for _ in $(seq 1 45); do
    if s3 list-buckets >/dev/null 2>&1; then ready=1; break; fi
    if [[ $(docker inspect --format '{{.State.Running}}' "$store") != true ]]; then break; fi
    sleep 1
done
if [[ $ready != 1 ]]; then
    docker logs --tail 40 "$store" >&2
    exit 1
fi
s3 create-bucket --bucket "$bucket" --object-lock-enabled-for-bucket >/dev/null
s3 put-object-lock-configuration --bucket "$bucket" --object-lock-configuration \
    '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"COMPLIANCE","Days":1}}}'

# Only the backup writer is available to the transport process. Simulate a lost
# completion marker upload after the encrypted archive has left the source.
export RCLONE_REAL=$(command -v rclone) RCLONE_CONFIG="$work/rclone.conf" MUK_BACKUP_REMOTE="fixture:$bucket/backups"
cat > "$work/rclone.conf" <<EOF
[fixture]
type = s3
provider = Other
env_auth = true
endpoint = $MUK_OBJECT_ENDPOINT
region = us-east-1
no_check_bucket = true
EOF
cat > "$work/bin/rclone" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [[ -f $WORK/fail-marker && ${*: -1} == fixture:*.json ]]; then exit 73; fi
exec "$RCLONE_REAL" "$@"
EOF
for tool in pg_dump pg_restore psql; do
    cat > "$work/bin/$tool" <<EOF
#!/usr/bin/env bash
set -euo pipefail
id=\$MUK_DR_SOURCE
if [[ \${PGPORT:-5432} == 5433 ]]; then id=\$MUK_DR_TARGET; fi
exec docker exec -i -e PGDATABASE=\$PGDATABASE "\$id" $tool -U "\$PGUSER" "\$@"
EOF
done
chmod 700 "$work/bin/"*
export PATH="$work/bin:$PATH" PGHOST=127.0.0.1 PGPORT=5432 PGDATABASE=muk_07d_source PGUSER=fixture_owner
export DJANGO_DEBUG=1 DJANGO_SECRET_KEY=synthetic-07d-admin-restore-secret-fixture-only-012345678901
export POSTGRES_HOST="$PGHOST" POSTGRES_PORT="$PGPORT" POSTGRES_DB="$PGDATABASE" POSTGRES_USER="$PGUSER"
export POSTGRES_PASSWORD=disposable-07d-source
python backend/manage.py migrate --noinput >/dev/null
python backend/manage.py shell -c '
from datetime import timedelta
from accounts.models import User, AccountRecovery, AccountSecurity
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone
u=User.objects.create_user("recovery-fixture@example.test", "synthetic-fixture-password-only")
AccountSecurity.objects.create(user=u, factor=b"synthetic archived factor", recovery_digests=["fixture"])
AccountRecovery.objects.create(user=u, version=u.session_version, claimant_digest="a"*64, status="PENDING",
    expires_at=timezone.now()+timedelta(minutes=10))
SessionStore().create()
' >/dev/null
psql -Xw -v ON_ERROR_STOP=1 <<'SQL'
CREATE TABLE retained_records (id integer PRIMARY KEY, value text);
INSERT INTO retained_records VALUES (1,'synthetic backup record');
CREATE ROLE fixture_backup LOGIN NOINHERIT;
GRANT USAGE ON SCHEMA public TO fixture_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO fixture_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO fixture_backup;
SQL
export PGUSER=fixture_backup
readonly=$(psql -XAtw -c "SELECT NOT has_table_privilege(current_user,'retained_records','UPDATE')")
test "$readonly" = t
age-keygen -o "$work/recovery/old.key" 2>/dev/null
age-keygen -o "$work/recovery/new.key" 2>/dev/null
export MUK_BACKUP_RECIPIENT=$(age-keygen -y "$work/recovery/old.key")
principal backup
catalogue=(python3 deploy/recovery/catalogue.py)
export CTL_ROOT="$work/catalogue" CTL_STAGE="$work/staging"
capture=("${catalogue[@]}" capture --root "$CTL_ROOT" --staging "$CTL_STAGE" --profile admin --release "$work/release.json")
touch "$work/fail-marker"
if "${capture[@]}"; then echo 'Interrupted upload was accepted' >&2; exit 1; fi
record=$(find "$CTL_ROOT" -name '*.json')
id=${record##*/}; id=${id%.json}
[[ $id =~ ^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{32}$ ]]
python3 -c 'import json,sys; data=json.load(open(sys.argv[1])); assert data["state"]=="interrupted" and data["failure"]=="transport_incomplete"' "$record"
rm -- "$work/fail-marker"
"${catalogue[@]}" resume --root "$CTL_ROOT" --staging "$CTL_STAGE" --profile admin --release "$work/release.json" --id "$id"
if "${catalogue[@]}" resume --root "$CTL_ROOT" --staging "$CTL_STAGE" --profile admin --release "$work/release.json" --id "$id"; then exit 1; fi
principal owner
test "$(s3 list-object-versions --bucket "$bucket" --prefix "backups/$id.dump.age" --query 'length(Versions)' --output text)" = 1
principal backup
export MUK_BACKUP_RECIPIENT=$(age-keygen -y "$work/recovery/new.key")
"${capture[@]}"
new_record=$(find "$CTL_ROOT" -name '*.json' ! -name "$id.json")
new_id=${new_record##*/}; new_id=${new_id%.json}

# The recovery reader independently checks retained version IDs and content.
principal recovery
verify=(python3 deploy/recovery/object_store.py)
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/recovery/retention.key" 2>/dev/null
openssl pkey -in "$work/recovery/retention.key" -pubout -out "$work/recovery/retention.pub"
for item in "$record" "$new_record"; do
    identity=${item##*/}; identity=${identity%.json}
    proof="$work/recovery/$identity.proof.json"
    "${verify[@]}" proof "$item" "$CTL_STAGE" "$proof"
    openssl dgst -sha256 -sign "$work/recovery/retention.key" -out "$proof.sig" "$proof"
    "${catalogue[@]}" retain --root "$CTL_ROOT" --id "$identity" --proof "$proof" --retention-key "$work/recovery/retention.pub"
done
archive_key="backups/$id.dump.age"
archive_version=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["retention"]["archive_version"])' "$record")
printf 'synthetic conflicting marker\n' > "$work/conflict.json"
if s3 put-object --bucket "$bucket" --key "$archive_key" --body "$work/conflict.json" >/dev/null 2>&1; then exit 1; fi
principal app
if s3 head-object --bucket "$bucket" --key "$archive_key" >/dev/null 2>&1; then exit 1; fi
principal backup
if s3 delete-object --bucket "$bucket" --key "$archive_key" --version-id "$archive_version" >/dev/null 2>&1; then exit 1; fi
principal owner
if s3 delete-object --bucket "$bucket" --key "$archive_key" --version-id "$archive_version" >/dev/null 2>&1; then exit 1; fi
if s3 put-object --bucket "$bucket" --key "$archive_key" --if-none-match '*' --body "$work/conflict.json" >/dev/null 2>&1; then exit 1; fi
s3 put-object --bucket "$bucket" --key "backups/$id.json" --body "$work/conflict.json" >/dev/null
principal recovery
if "${catalogue[@]}" inspect --root "$CTL_ROOT" --staging "$CTL_STAGE" --id "$id" --health "$work/recovery/health.json"; then exit 1; fi
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["status"]=="unverified"' "$work/recovery/health.json"
if "${verify[@]}" proof "$record" "$CTL_STAGE" "$work/recovery/conflict-proof.json"; then exit 1; fi

# Source can no longer answer. The restore uses distinct PostgreSQL credentials
# and the independently signed, version-pinned archives, including the old key.
docker stop --time 10 "$MUK_DR_SOURCE" >/dev/null
restore_start=$(date +%s)
for identity in "$id" "$new_id"; do
    "${verify[@]}" fetch "$CTL_ROOT/$identity.json" "$work/recovery" "$work/recovery/$identity.age" \
        --proof "$work/recovery/$identity.proof.json" --retention-key "$work/recovery/retention.pub"
done
if age -d -i "$work/recovery/new.key" "$work/recovery/$id.age" >/dev/null 2>&1; then exit 1; fi
if age -d -i "$work/recovery/unavailable.key" "$work/recovery/$id.age" >/dev/null 2>&1; then exit 1; fi
if age -d -i "$work/recovery/old.key" "$work/recovery/$new_id.age" >/dev/null 2>&1; then exit 1; fi
age -d -i "$work/recovery/new.key" "$work/recovery/$new_id.age" >/dev/null
head -c 200 "$work/recovery/$id.age" > "$work/recovery/truncated.age"
if age -d -i "$work/recovery/old.key" "$work/recovery/truncated.age" >/dev/null 2>&1; then exit 1; fi
export PGPORT=5433 PGDATABASE=muk_recovery_admin_fixture PGUSER=fixture_recovery
age -d -i "$work/recovery/old.key" "$work/recovery/$id.age" | pg_restore -w --exit-on-error --single-transaction --no-owner --no-privileges -d "$PGDATABASE"
test "$(psql -XAtw -c 'SELECT count(*) FROM retained_records WHERE id=1')" = 1
expected=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["migrations_sha256"])' "$record")
actual=$(psql -XAtw -c 'SELECT app, name FROM django_migrations ORDER BY app COLLATE "C", name COLLATE "C"' | sha256sum)
test "$expected" = "${actual%% *}"
export POSTGRES_PORT="$PGPORT" POSTGRES_DB="$PGDATABASE" POSTGRES_USER="$PGUSER"
export POSTGRES_PASSWORD=disposable-07d-target MUK_ADMIN_RESTORE=isolated
archive_sha=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ciphertext"]["sha256"])' "$record")
python backend/manage.py migrate --check
for _ in 1 2; do
    python backend/manage.py quarantine_admin_restore --migration-sha256 "$expected" --archive-sha256 "$archive_sha"
done
python backend/manage.py shell -c '
from accounts.models import AccountRecovery, AccountSecurity, AuditEvent
from django.contrib.sessions.models import Session
state=AccountSecurity.objects.get()
assert not Session.objects.exists() and state.restore_pending and not state.recovery_digests
assert bytes(state.factor) == b"synthetic archived factor"
assert AccountRecovery.objects.get().status == "CLOSED"
assert AuditEvent.objects.filter(action="admin_restore_quarantined").count() == 1
' >/dev/null
psql -Xw -v ON_ERROR_STOP=1 -c 'CREATE ROLE fixture_restored_login LOGIN' >/dev/null
psql -Xw -v ON_ERROR_STOP=1 -v database_name="$PGDATABASE" -v runtime_role=fixture_restored_login \
    < deploy/production/runtime-grants.sql >/dev/null
restricted=$(psql -XAtw -c "SELECT has_table_privilege('fixture_restored_login','accounts_user','SELECT') AND NOT has_table_privilege('fixture_restored_login','accounts_user','DELETE')")
test "$restricted" = t
python3 - "$out" "$record" "$started" "$restore_start" <<'PY'
import json, os, pathlib, sys, time
out, record, start, restore = sys.argv[1:]
row=json.loads(pathlib.Path(record).read_text())
report=dict(status='passed', source_commit=os.environ['GITHUB_SHA'], capture_seconds=row['capture_seconds'],
            transfer_seconds=row['transfer_seconds'], isolated_recovery_seconds=int(time.time())-int(restore),
            rehearsal_seconds=int(time.time())-int(start), immutable_versions=True, independently_verified=True,
            interrupted_transport_resumed=True, conflicting_marker_rejected=True, observer_role_separation=True,
            admin_host_loss=True, migration_state_verified=True, admin_auth_quarantined=True, restored_acl_verified=True,
            new_and_archived_key_verified=True,
            wrong_unavailable_revoked_and_truncated_rejected=True)
pathlib.Path(out).write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
PY
