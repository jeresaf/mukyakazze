#!/usr/bin/env bash
# Matched, disposable PostgreSQL/renderer experiments. Acceptance jobs remain separate.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${POSTGRES_DB:-} == muk_perf_ci && ${POSTGRES_HOST:-} == 127.0.0.1 ]]
[[ ${PG_CONTAINER:?} =~ ^[a-f0-9]{64}$ ]]
layout=${PERF_R2_ALTERNATIVE:?}
case "$layout" in admission|distribution|split2|split4|renderer|renderer-quota) ;; *) exit 2 ;; esac
root=$(mktemp -d "$RUNNER_TEMP/muk-07er2-$layout.XXXXXXXX")
out="$RUNNER_TEMP/muk-07er2-$layout"
mkdir -p "$out"
backend="$PWD/backend"
trap 'if [[ $root == "$RUNNER_TEMP"/muk-07er2-"$layout".* ]]; then rm -rf -- "$root"; fi' EXIT

export POSTGRES_IMAGE=$(docker inspect --format '{{.Image}}' "$PG_CONTAINER")
export RENDERER_IMAGE=$(docker image inspect --format '{{.Id}}' muk-ops-renderer)
export BACKEND_TREE=$(git rev-parse 'HEAD:backend')
export REQUIREMENTS_SHA256=$(sha256sum backend/requirements.lock.txt | cut -d' ' -f1)
[[ $RENDERER_IMAGE == sha256:* && $POSTGRES_IMAGE == sha256:* ]]
python -m pip freeze > "$out/dependencies.txt"
python - "$out" <<'PY'
import json
import os
import platform
import sys
from pathlib import Path

affinity = sorted(os.sched_getaffinity(0))
if len(affinity) != 4:
    raise SystemExit("The matched experiment requires the original four-CPU allocation")
caps = {}
for name in ("memory.max", "cpu.max"):
    path = Path("/sys/fs/cgroup", name)
    if path.is_file():
        caps[name] = path.read_text().strip()
caps["memory_host_kib"] = int(Path("/proc/meminfo").read_text().splitlines()[0].split()[1])
(Path(sys.argv[1]) / "allocation.json").write_text(json.dumps({
    "source_commit": os.environ["GITHUB_SHA"],
    "affinity": affinity,
    "kernel": platform.release(),
    "python": platform.python_version(),
    "limits": caps,
    "maximum_persistent_web_connections": 16,
    "dedicated_runner_per_comparison": True,
    **{key.lower(): os.environ[key] for key in ("POSTGRES_IMAGE", "RENDERER_IMAGE", "BACKEND_TREE", "REQUIREMENTS_SHA256")},
}, indent=2) + "\n")
PY

trial() {
    local label=$1 trial_layout=$2 status=0
    local render_arm=scheduled
    local -a render_settings=()
    if [[ $layout == renderer ]]; then
        render_arm=idle
        if [[ $trial_layout == renderer ]]; then render_arm=active; fi
        trial_layout=control
    fi
    if [[ $layout == renderer-quota ]]; then
        render_arm=active
        local cap=2
        if [[ $trial_layout == renderer-quota ]]; then cap=1; fi
        render_settings=(PERF_RENDER_CPUS="$cap")
        trial_layout=control
    fi
    local data="$root/$label"
    mkdir -m 700 "$data" "$data/custody" "$data/scratch"
    local -a command=(python "$backend/performance_qualification.py")
    if [[ $layout == renderer || $layout == renderer-quota ]]; then
        openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=127.0.0.1' \
            -addext 'subjectAltName=IP:127.0.0.1' -keyout "$data/tls.key" -out "$data/tls.crt" 2>/dev/null
        command=(env TRUST_HTTPS_PROXY=1 python -c '
import os
from performance_https import proxy
from performance_qualification import PORT, main

with proxy(PORT, "tls.crt", "tls.key", "https-results.json") as port:
    os.environ["PERF_HTTPS_PORT"] = str(port)
    os.environ["PERF_HTTPS_CERT"] = os.path.abspath("tls.crt")
    main()
')
    fi
    docker exec -i "$PG_CONTAINER" psql -U muk_perf_ci -d postgres -v ON_ERROR_STOP=1 >/dev/null <<'SQL'
DROP DATABASE muk_perf_ci WITH (FORCE);
CREATE DATABASE muk_perf_ci OWNER muk_perf_ci;
SQL
    (
        cd "$backend"
        python manage.py migrate --noinput
        cd "$data"
        PYTHONPATH="$backend:$backend/tests" PERF_R2_LAYOUT="$trial_layout" PERF_RENDER_ARM="$render_arm" \
        PERF_ADVISORY_TIMING=1 \
        PERF_QUEUE_DETAIL=1 PERF_OPS_OCCUPANCY=1 PERF_OPS_ATTRIBUTION=1 PERF_OPS_COMPARISON=1 \
        PERF_PUBLICATION_MIXED=1 PERF_PUBLICATION_ENDURANCE=1 PERF_OPS_DURATION=120 \
        MUK_MAGAZINE_SIMULATION=1 MUK_GATEWAY_REAL_RENDER_IMAGE="$RENDERER_IMAGE" \
        MUK_RENDER_ARTIFACT_ROOT="$data/custody" PERF_PUBLICATION_SCRATCH="$data/scratch" \
            env "${render_settings[@]}" "${command[@]}"
    ) >"$data/trial.log" 2>&1 || status=$?
    if [[ -f $data/performance-results.json ]]; then
        mv -- "$data/performance-results.json" "$out/$label.json"
    fi
    if [[ -f $data/https-results.json ]]; then
        mv -- "$data/https-results.json" "$out/$label.https.json"
    fi
    if (( status != 0 )); then
        tail -n 60 "$data/trial.log" > "$out/$label.failure.log"
    fi
    printf '%s\n' "$status" > "$out/$label.exit"
}

trial control-first control
trial alternative-second "$layout"
trial alternative-first "$layout"
trial control-second control
python scripts/summarize-worker-layouts.py "$out" "$layout"
