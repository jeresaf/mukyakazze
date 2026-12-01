#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${POSTGRES_DB:-} == muk_07b_upgrade && ${POSTGRES_USER:-} == muk_07b_fixture ]]
[[ ${POSTGRES_HOST:-} == 127.0.0.1 && -d ${RUNNER_TEMP:?} ]]
umask 077
work=$(mktemp -d "$RUNNER_TEMP/muk-07b-upgrade.XXXXXXXX")
trap 'if [[ $work == "$RUNNER_TEMP"/muk-07b-upgrade.* ]]; then rm -rf -- "$work"; fi' EXIT
baseline=86553c1950071a44b290001fc628a205cc2ddd77
git archive "$baseline" backend | tar -x -C "$work"
python "$work/backend/manage.py" migrate --noinput
python "$work/backend/manage.py" provision_roles
python "$work/backend/manage.py" shell -c 'from accounts.models import User; user=User.objects.create_user("retained@example.test", "synthetic-retained-password"); assert user.pk'
export PGHOST="$POSTGRES_HOST" PGUSER="$POSTGRES_USER" PGPASSWORD="$POSTGRES_PASSWORD"
[[ ${MUK_07B_PG_CONTAINER:?} =~ ^[a-f0-9]{64}$ ]]
pg=(docker exec -i "$MUK_07B_PG_CONTAINER")
"${pg[@]}" pg_dump -U "$PGUSER" -Fc --no-owner --no-acl "$POSTGRES_DB" > "$work/checkpoint.dump"
"${pg[@]}" pg_restore --list < "$work/checkpoint.dump" > /dev/null
"${pg[@]}" createdb -U "$PGUSER" muk_07b_upgrade_clone
"${pg[@]}" pg_restore -U "$PGUSER" --exit-on-error --single-transaction --no-owner --no-acl -d muk_07b_upgrade_clone < "$work/checkpoint.dump"
export POSTGRES_DB=muk_07b_upgrade_clone MUK_MFA_MODE=enforced
export MUK_MFA_KEYS=$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
python backend/manage.py migrate --noinput
python backend/manage.py migrate --check
python backend/manage.py check
python backend/manage.py shell -c 'from accounts.models import User; from django.test import Client; user=User.objects.get(email="retained@example.test"); assert user.check_password("synthetic-retained-password"); user.is_staff=True; user.save(update_fields=["is_staff"]); c=Client(enforce_csrf_checks=True); token=c.get("/api/v1/admin/auth/session/").json()["csrf_token"]; r=c.post("/api/v1/admin/auth/login/",{"email":user.email,"password":"synthetic-retained-password"},content_type="application/json",HTTP_X_CSRFTOKEN=token); assert r.status_code==403 and r.json()["code"]=="mfa_unavailable"'
# Roll back the application in the clone while retaining its schema and MFA policy.
python "$work/backend/manage.py" migrate --check
python "$work/backend/manage.py" check
python "$work/backend/manage.py" shell -c 'from accounts.models import User; assert User.objects.get(email="retained@example.test").is_staff'
printf '%s\n' 'Verified baseline backup, fresh clone upgrade, retained password, fail-closed MFA and schema-compatible application rollback.'
