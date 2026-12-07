#!/usr/bin/env bash
# Verify a custom-format age backup in an isolated PostgreSQL 17 instance.
set -euo pipefail
if (( $# != 3 )) || [[ ! -s $1 || ! -f $2 || ! $3 =~ ^sha256:[a-f0-9]{64}$ ]]; then
    echo 'Usage: local-dashboard-restore-check.sh BACKUP.age IDENTITY POSTGRES_IMAGE_ID' >&2
    exit 2
fi
backup=$1
identity=$2
image=$3
command -v age >/dev/null || { echo 'Install age to verify the backup.' >&2; exit 1; }
timeout -k 2s 15s docker image inspect "$image" >/dev/null
work=$(mktemp -d)
name="muk-restore-${work##*.}"
name=${name,,}
cleanup() {
    local code=$?
    trap - EXIT
    if [[ -n ${container:-} ]]; then
        timeout -k 2s 20s docker rm -f "$container" >/dev/null || {
            echo "Could not remove isolated restore container $container." >&2
            code=1
        }
    fi
    rmdir "$work"
    exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

container=$(timeout -k 2s 20s docker create --name "$name" --pull never --network none \
    --cpus 1 --memory 384m --memory-swap 384m \
    --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,nodev,size=256m \
    --env POSTGRES_DB=muk_restore --env POSTGRES_HOST_AUTH_METHOD=trust \
    "$image" -c listen_addresses='')
timeout -k 2s 20s docker start "$container" >/dev/null

# The temporary initialization postmaster also serves a Unix socket. A
# successful session with PID 1 confirms the final server is running.
ready=false
for _ in {1..30}; do
    if [[ $(timeout -k 1s 3s docker exec "$container" sh -ec '
        test "$(head -n 1 "$PGDATA/postmaster.pid")" = 1
        exec pg_isready -U postgres -d muk_restore -t 2
    ' 2>/dev/null) == *'accepting connections' ]]; then
        ready=true
        break
    fi
    sleep 1
done
if [[ $ready != true ]]; then
    echo 'Isolated PostgreSQL did not become ready.' >&2
    exit 1
fi

if ! timeout -k 5s 180s age --decrypt -i "$identity" "$backup" |
     timeout -k 5s 180s docker exec -i "$container" pg_restore \
         --exit-on-error --single-transaction --no-owner --no-acl -U postgres -d muk_restore 2>/dev/null; then
    echo 'Backup decryption or isolated restore failed.' >&2
    exit 1
fi
# Verify application tables are readable without emitting records or counts.
if ! timeout -k 2s 15s docker exec -i "$container" \
    psql -Xq -v ON_ERROR_STOP=1 -U postgres -d muk_restore >/dev/null 2>&1 <<'SQL'
BEGIN READ ONLY;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM django_migrations) THEN
        RAISE EXCEPTION 'Missing migration history';
    END IF;
    PERFORM 1 FROM accounts_user LIMIT 1;
    PERFORM 1 FROM events_occurrence LIMIT 1;
    PERFORM 1 FROM editorial_issue LIMIT 1;
END
$$;
COMMIT;
SQL
then
    echo 'Restored application schema check failed.' >&2
    exit 1
fi
echo 'Encrypted backup restored and application schema checked in isolation.'
