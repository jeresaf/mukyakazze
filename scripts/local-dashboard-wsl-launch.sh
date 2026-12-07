#!/usr/bin/env bash
set -euo pipefail

mode=${1:-check-docker}
case "$mode" in check-docker|start-docker) ;; *) exit 2 ;; esac
docker_ready() {
    timeout -k 2s 25s docker version --format '{{.Server.Version}}' >/dev/null 2>&1
}
if ! docker_ready; then
    if [[ $mode == start-docker ]]; then
        timeout -k 2s 20s sudo -n systemctl start docker ||
            echo 'Automatic Docker startup failed or requires an interactive sudo session.' >&2
    fi
    if ! docker_ready; then
        echo 'Docker is unavailable. In this WSL distribution, run sudo systemctl start docker and check docker info.' >&2
        exit 1
    fi
fi
export MUK_DASHBOARD_PROJECT=mukyakazze-wsl MUK_DASHBOARD_PORT=8081
exec bash "$(dirname -- "${BASH_SOURCE[0]}")/local-dashboard.sh" start
