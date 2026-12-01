#!/usr/bin/env bash
# Run under the existing authorized web-host operator, outside the web container.
set -euo pipefail
root=${1:?canonical protected sample directory}
interpolation=${2:?protected reviewed Compose environment}
verification=${3:?verification mount directory}
case "$root:$interpolation:$verification" in /*:/*:/*) ;; *) exit 2 ;; esac
compose=(docker compose --env-file "$interpolation" -p mukyakazze-production -f compose.production.yaml)
agent=(python3 deploy/operations/agent.py)
for role in admin backend; do
    source=edge
    if [[ $role == backend ]]; then source=backend; fi
    id=$("${compose[@]}" ps -q "$role")
    [[ $id =~ ^[a-f0-9]{64}$ ]]
    # Tail remains bounded even when the driver delivered more than a minute of data.
    docker logs --since 65s --tail 12001 "$id" 2>/dev/null | "${agent[@]}" "$source" "$root"
done
"${agent[@]}" node "$root" --mount verification "$verification"
json=$("${compose[@]}" exec -T backend python manage.py magazine_health --inventory 2>/dev/null) || true
if [[ -n $json ]]; then printf '%s\n' "$json" | "${agent[@]}" magazine "$root"; fi
