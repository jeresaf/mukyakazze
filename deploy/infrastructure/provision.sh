#!/usr/bin/env bash
# No package upgrades, disk formatting, service starts or firewall edits.
set -euo pipefail
[[ "$(uname -s)" == Linux ]]
role=${1:?web, dispatcher or backup}
policy=${2:?absolute storage policy}
operation=${3:---check}
case "$role" in web|dispatcher|backup) ;; *) exit 2 ;; esac
for tool in python3 openssl findmnt mountpoint flock; do command -v "$tool" >/dev/null; done
if [[ $role == backup ]]; then
    for tool in pg_dump pg_restore age rclone; do command -v "$tool" >/dev/null; done
else
    docker compose version >/dev/null
fi
case "$operation" in
  --check) python3 deploy/infrastructure/storage.py "$role" "$policy" ;;
  --initialize-storage)
    [[ $(id -u) == 0 ]]
    python3 deploy/infrastructure/storage.py "$role" "$policy" --initialize ;;
  *) exit 2 ;;
esac
