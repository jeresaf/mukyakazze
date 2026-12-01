#!/usr/bin/env bash
# Use only the PostgreSQL service allocated to this runner.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${POSTGRES_DB:-} == muk_perf_ci && ${POSTGRES_HOST:-} == 127.0.0.1 ]]
[[ ${PG_CONTAINER:?} =~ ^[a-f0-9]{64}$ ]]
base=48412398d0423440ed30174e0baa471b2c7f8f3e
root=$(mktemp -d "$RUNNER_TEMP/muk-07cr-pair.XXXXXXXX")
mkdir -p "$RUNNER_TEMP/muk-07cr-pair"
out="$RUNNER_TEMP/muk-07cr-pair"
trap 'if [[ $root == "$RUNNER_TEMP"/muk-07cr-pair.* ]]; then rm -rf -- "$root"; fi' EXIT
git archive "$base" backend | tar -x -C "$root"

python3 - "$out/probes.json" <<'PY'
import json, os, pathlib, statistics, subprocess, sys, time
fixture=os.environ['PG_CONTAINER']
arms, cpu = {}, {}
def cpu_usec():
    output=subprocess.check_output(['docker','exec',fixture,'cat','/sys/fs/cgroup/cpu.stat'],text=True)
    return int(dict(line.split() for line in output.splitlines())['usage_usec'])
for label,user in [('fixture_role','muk_perf_ci'),('nonexistent_role','root')]*2:
    samples=arms.setdefault(label, [])
    before=cpu_usec()
    for _ in range(16):
        started=time.monotonic()
        result=subprocess.run(['docker','exec',fixture,'pg_isready','-U',user,'-d','muk_perf_ci'],capture_output=True)
        assert result.returncode==0
        samples.append((time.monotonic()-started)*1000)
    cpu[label]=cpu.get(label,0)+cpu_usec()-before
raw=subprocess.check_output(['docker','logs',fixture], stderr=subprocess.STDOUT, text=True)
count=raw.count('role "root" does not exist')
assert count==32
data={'source_commit':os.environ['GITHUB_SHA'],'deliberate_invalid_probe_log_events':count,
      'observations':{name:{'count':len(values),'median_wall_ms':round(statistics.median(values),2),
                            'mean_container_cpu_ms':round(cpu[name]/len(values)/1000,3),
                            'p95_wall_ms':round(sorted(values)[30],2)} for name, values in arms.items()}}
pathlib.Path(sys.argv[1]).write_text(json.dumps(data,indent=2))
print(json.dumps(data))
PY

reset() {
  docker exec -i "$PG_CONTAINER" psql -U muk_perf_ci -d muk_perf_ci -v ON_ERROR_STOP=1 >/dev/null <<'SQL'
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
SQL
}
trial() {
  local dir=$1 candidate=$2 tag=$3 observe=$4 index=$5 rc=0
  reset 2>/dev/null
  (cd "$dir" && python manage.py migrate --noinput >/dev/null)
  if [[ $index == 1 ]]; then
    docker exec "$PG_CONTAINER" psql -U muk_perf_ci -d muk_perf_ci -v ON_ERROR_STOP=1 -c \
      'CREATE INDEX test_perf_editorial_date_pk ON events_occurrence (editorial_date, id)' >/dev/null
  fi
  (cd "$dir" && GITHUB_SHA="$candidate" PERF_OPS_OCCUPANCY="$observe" PERF_OPS_ATTRIBUTION="$observe" \
     PERF_OPS_COMPARISON=1 python performance_qualification.py) >/dev/null 2>&1 || rc=$?
  cp "$dir/performance-results.json" "$out/$tag.json"
  python3 - "$out/$tag.json" "$rc" "$tag" <<'PY'
import json, pathlib, sys
report=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert report['correctness_passed'] and report['mixed']['correctness_passed']
print(json.dumps({'trial':sys.argv[3],'exit':int(sys.argv[2]),'source_commit':report['source_commit'],
    'report_p95_ms':report['measurements']['report']['p95_ms'], 'listing_p95_ms':report['measurements']['listing']['p95_ms'],
    'report_explain_ms':[plan['execution_ms'] for plan in report['query_execution_plans']['report']],
    'cpu_affinity':report['server']['affinity_cpu_count']}))
PY
}
trial "$root/backend" "$base" baseline 0 0
trial "$PWD/backend" "$GITHUB_SHA" candidate-control 0 0
trial "$PWD/backend" "$GITHUB_SHA" candidate-observed 1 0
trial "$PWD/backend" "$GITHUB_SHA" candidate-index-experiment 0 1
