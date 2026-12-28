#!/usr/bin/env bash
# Diagnostic comparisons run only on the PostgreSQL service allocated to this job.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${POSTGRES_DB:-} == muk_perf_ci && ${POSTGRES_HOST:-} == 127.0.0.1 ]]
[[ ${PG_CONTAINER:?} =~ ^[a-f0-9]{64}$ ]]
baseline=0b6e34409ddb675d68a4e1a8aec05e6cea406330
candidate=${GITHUB_SHA:?}
workspace=$PWD
root=$(mktemp -d "$RUNNER_TEMP/muk-07er-pair.XXXXXXXX")
out="$RUNNER_TEMP/muk-07er-pair"
mkdir -p "$out"
trap 'if [[ $root == "$RUNNER_TEMP"/muk-07er-pair.* ]]; then rm -rf -- "$root"; fi' EXIT
git archive "$baseline" backend | tar -x -C "$root"
# Apply only the pinned security backport to the disposable historical tree.
# Both the original inputs and the resulting pair must match byte for byte.
export BASELINE_SECURITY_PATCH=e191e1364139db28391cb88d621c932be82afe83
for file in backend/requirements.lock.txt backend/requirements.txt; do
    git show "$BASELINE_SECURITY_PATCH^:$file" | cmp - "$root/$file"
done
git diff "$BASELINE_SECURITY_PATCH^" "$BASELINE_SECURITY_PATCH" -- \
    backend/requirements.lock.txt backend/requirements.txt | (cd "$root" && git apply -)
cmp "$root/backend/requirements.lock.txt" backend/requirements.lock.txt
cmp "$root/backend/requirements.txt" backend/requirements.txt

export BASELINE_TREE=$(git rev-parse "$baseline:backend")
export CANDIDATE_TREE=$(git rev-parse "$candidate:backend")
export POSTGRES_IMAGE=$(docker inspect --format '{{.Image}}' "$PG_CONTAINER")
export REQUIREMENTS_SHA256=$(sha256sum backend/requirements.lock.txt | cut -d' ' -f1)
export RENDERER_IMAGE=$(docker image inspect --format '{{.Id}}' muk-07er-renderer)
[[ $RENDERER_IMAGE == sha256:* && $POSTGRES_IMAGE == sha256:* ]]
python -m pip freeze > "$out/dependencies.txt"

run_trial() {
    local label=$1 source=$2 backend=$3 status=0
    local data="$root/$label"
    mkdir -m 700 "$data" "$data/custody" "$data/scratch"
    docker exec -i "$PG_CONTAINER" psql -U muk_perf_ci -d postgres -v ON_ERROR_STOP=1 >/dev/null <<'SQL'
DROP DATABASE muk_perf_ci WITH (FORCE);
CREATE DATABASE muk_perf_ci OWNER muk_perf_ci;
SQL
    (
        cd "$backend"
        python manage.py migrate --noinput >/dev/null
        GITHUB_SHA="$source" PYTHONPATH="$backend:$backend/tests" \
        PERF_OPS_OCCUPANCY=1 PERF_OPS_ATTRIBUTION=1 PERF_OPS_COMPARISON=1 PERF_ADVISORY_TIMING=1 \
        PERF_PUBLICATION_MIXED=1 PERF_PUBLICATION_ENDURANCE=1 PERF_OPS_DURATION=120 \
        MUK_MAGAZINE_SIMULATION=1 MUK_GATEWAY_REAL_RENDER_IMAGE="$RENDERER_IMAGE" \
        MUK_RENDER_ARTIFACT_ROOT="$data/custody" PERF_PUBLICATION_SCRATCH="$data/scratch" \
            python performance_qualification.py
    ) >"$data/trial.log" 2>&1 || status=$?
    if [[ -f $backend/performance-results.json ]]; then
        mv -- "$backend/performance-results.json" "$out/$label.json"
    fi
    if (( status != 0 )); then
        tail -n 80 "$data/trial.log" > "$out/$label.failure.log"
    fi
    printf '%s\n' "$status" > "$out/$label.exit"
}

run_trial baseline-first "$baseline" "$root/backend"
run_trial candidate-second "$candidate" "$workspace/backend"
run_trial candidate-first "$candidate" "$workspace/backend"
run_trial baseline-second "$baseline" "$root/backend"

python - "$out" "$baseline" "$candidate" <<'PY'
import json
import math
import os
import sys
from pathlib import Path

out, baseline, candidate = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
labels = ("baseline-first", "candidate-second", "candidate-first", "baseline-second")
sources = (baseline, candidate, candidate, baseline)
reports = {}
latency_gates = {}
for label, source in zip(labels, sources):
    report = json.loads((out / f"{label}.json").read_text())
    assert report["source_commit"] == source
    assert report["seed_occurrences"] == 50_000 and report["concurrent_sessions"] == 50
    assert report["server"]["configuration"] == "4x4"
    assert int((out / f"{label}.exit").read_text()) == 0
    sections = {"standalone": report, **{
        name: report[name] for name in ("mixed", "publication_mixed", "publication_endurance")
    }}
    assert all(section["correctness_passed"] for section in sections.values())
    assert report["publication_endurance"]["requested_duration_seconds"] == 120
    if label.startswith("candidate-"):
        for group, section in sections.items():
            for metric in ("date_filter", "report"):
                reading = section["measurements"].get(metric)
                if not reading or reading["budget_p95_ms"] != 500:
                    raise ValueError(f"{label} {group}: missing {metric} evidence at the 500 ms budget")
                p95, met = reading["p95_ms"], reading["budget_met"]
                # The producer compares the unrounded p95, then rounds the published number.
                if (type(p95) not in (int, float) or not math.isfinite(p95) or p95 < 0
                        or type(met) is not bool or (p95 != 500 and met != (p95 < 500))):
                    raise ValueError(f"{label} {group}: inconsistent {metric} latency evidence")
    # Print only post-run aggregate diagnostics. Historical baselines may lack them.
    if label.startswith("candidate-"):
        for name in ("publication_mixed", "publication_endurance"):
            latency = sections[name]["diagnostics"]["report_latency"]
            print(json.dumps({"trial": label, "phase": name, "report_latency": latency}))
    latency_gates[label] = {
        group: {
            "latency_targets_met": section["latency_targets_met"],
            "measurements": {
                metric: {key: value[key] for key in ("p95_ms", "budget_p95_ms", "budget_met")}
                for metric, value in section["measurements"].items()
                if value["budget_p95_ms"] is not None
            },
        }
        for group, section in sections.items()
    }
    reports[label] = {
        group: {metric: value["p95_ms"] for metric, value in section["measurements"].items()
                if metric in {"listing", "date_filter", "report", "publication_download"}}
        for group, section in sections.items()
    }

pairs = [("baseline-first", "candidate-second"), ("baseline-second", "candidate-first")]
deltas = {
    section: {
        metric: [round(reports[b][section][metric] - reports[a][section][metric], 2) for a, b in pairs]
        for metric in metrics
    }
    for section, metrics in reports[labels[0]].items()
}
result = {
    "baseline": baseline, "candidate": candidate, "order": labels,
    "environment": {key.lower(): os.environ[key] for key in (
        "BASELINE_TREE", "BASELINE_SECURITY_PATCH", "CANDIDATE_TREE", "POSTGRES_IMAGE", "RENDERER_IMAGE", "REQUIREMENTS_SHA256"
    )},
    "p95_ms": reports, "candidate_minus_baseline_p95_ms": deltas,
    "latency_gates": latency_gates,
    "candidate_latency_targets_met": all(
        section["latency_targets_met"] and all(
            metric["budget_met"] for metric in section["measurements"].values()
        )
        for label in ("candidate-second", "candidate-first")
        for section in latency_gates[label].values()
    ),
}
(out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result))

# Keep the comparison available for diagnosis when a candidate misses its budget.
# Surface the miss in Actions as well as in the retained JSON.
for label in ("candidate-second", "candidate-first"):
    for group, section in latency_gates[label].items():
        misses = [
            f"{name} p95 {value['p95_ms']} ms (limit {value['budget_p95_ms']} ms)"
            for name, value in section["measurements"].items() if not value["budget_met"]
        ]
        if misses or not section["latency_targets_met"]:
            # Escape Actions workflow command metacharacters in annotation text.
            detail = "; ".join(misses) or "group latency target missed"
            detail = detail.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::warning title=Paired candidate latency budget missed::{label} {group}: {detail}")
PY
