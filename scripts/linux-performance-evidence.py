"""Workload plans and fail-closed evidence validation for Phase 07E-R3."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

BASELINE = '876c67c556342eed5f9be38735cb7f799e27d87a'
POSTGRES = 'postgres:17@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9'
COUNT_64_MIB = 64 * 1024**2
IMAGE = re.compile(r'sha256:[a-f0-9]{64}')
SCALE_LANES = ('scale-1', 'scale-2', 'scale-3')
DURATIONS = {'original-120s': 120, 'endurance-15m': 900, 'endurance-60m-1': 3600,
             'endurance-60m-2': 3600, 'backup-overlap': 120, 'private-https': 120}
SUITE = (*SCALE_LANES, *DURATIONS)
evaluate_scale = runpy.run_path(str(Path(__file__).with_name('qualify-controlled-performance.py')))['evaluate']


def plan(commit, mode):
    if mode == 'compare':
        return [definition('matched-scale', sha) for sha in (BASELINE, commit, commit, BASELINE)]
    lanes = SUITE if mode == 'suite' else SCALE_LANES
    return [definition(lane, commit) for lane in lanes]


def definition(lane, commit):
    return {'lane': lane, 'source_commit': commit, 'duration_seconds': DURATIONS.get(lane, 0),
            'backup_overlap': lane == 'backup-overlap', 'private_https': lane == 'private-https',
            'matched_comparison': lane == 'matched-scale', 'seed_occurrences': 50000,
            'concurrent_sessions': 50, 'worker_processes': 4, 'threads_per_worker': 4,
            'web_connection_limit': 16, 'database_connection_age_seconds': 60,
            'read_p95_ms': 500, 'write_p95_ms': 1000, 'reporting_objective_ms': 400}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('Duplicate evidence field')
        return obj

    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def normalized_name(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def source_inputs(commit):
    paths = ('backend/requirements.txt', 'backend/requirements.lock.txt', 'backend/Dockerfile',
             'deploy/renderer/Dockerfile', 'apps/admin-web/package-lock.json',
             'backend/performance_qualification.py', 'backend/publication_performance.py',
             'backend/performance_https.py', '.github/workflows/performance-qualification.yml',
             '.github/workflows/operational-reliability.yml', 'scripts/qualify-linux-performance.py',
             'scripts/linux-performance-evidence.py', 'scripts/linux-performance-bridge.py')
    files = {}
    for path in paths:
        contents = subprocess.check_output(['git', 'show', f'{commit}:{path}'], timeout=30)
        files[path] = hashlib.sha256(contents).hexdigest()
        if path == 'backend/requirements.lock.txt':
            packages = {}
            for line in contents.decode().splitlines():
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                name, version = line.split('==')
                packages[normalized_name(name)] = version
        if path == 'apps/admin-web/package-lock.json':
            lock = json.loads(contents)['packages']
            npm = {name: entry['version'] for name, entry in lock.items() if name}
            direct = sorted(f'node_modules/{name}' for group in ('dependencies', 'devDependencies')
                            for name in lock[''][group])
    tree = subprocess.check_output(['git', 'rev-parse', f'{commit}^{{tree}}'], text=True, timeout=30).strip()
    return {'git_tree': tree, 'files_sha256': files, 'python_lock': packages, 'npm_lock': npm, 'npm_direct': direct}


def runtime_matches(summary, source):
    commit = summary['source_commit']
    if summary['postgres_image'] != POSTGRES or summary['source_inputs'] != source:
        return False
    runtime = summary['runtime']
    for component, image in (('app', summary['app_images'][commit]),
                             ('renderer', summary['renderer_images'][commit])):
        measured = runtime[component]
        if (measured['image'] != image or measured['os'] != 'linux'
                or measured['architecture'] != summary['docker_architecture']
                or not re.fullmatch(r'3\.13\.\d+', measured['python'])
                or any(measured['packages'].get(name) != version for name, version in source['python_lock'].items())
                or measured['packages'].keys() - source['python_lock'].keys() - {'pip', 'setuptools', 'wheel'}):
            return False
    db = runtime['postgres']
    installed = runtime['renderer']['npm_packages']
    return (bool(re.fullmatch(r'v22\.\d+\.\d+', runtime['renderer']['node']))
            and all(name in installed for name in source['npm_direct'])
            and all(source['npm_lock'].get(name) == version for name, version in installed.items())
            and db['image'] == summary['postgres_image_id'] and db['os'] == 'linux'
            and db['architecture'] == summary['docker_architecture']
            and bool(re.fullmatch(r'postgres \(PostgreSQL\) 17\.\d+(?: .*)?', db['version'])))


def section_passed(section):
    return section['correctness_passed'] is True and section['latency_targets_met'] is True


def measurement(value, count, status):
    return (type(count) is int and count > 0 and value['requests'] == count
            and value['statuses'] == {status: count} and type(value['statuses'][status]) is int
            and type(value['p95_ms']) in (int, float) and 0 <= value['p95_ms'] < float('inf'))


def measured_routes(section):
    measures = section['measurements']
    required = {'listing', 'date_filter', 'report', 'create', 'publication_download', 'custody'}
    if not required <= measures.keys() or measures.keys() - required - {'compile', 'workbook_export'}:
        return False
    for route, item in measures.items():
        if not measurement(item, item['requests'], '201' if route == 'create' else '200'):
            return False
        if route in ('listing', 'date_filter', 'report', 'create'):
            limit = 1000 if route == 'create' else 500
            if item['budget_p95_ms'] != limit or item['budget_met'] is not True or item['p95_ms'] >= limit:
                return False
    return True


def backup_overlap_passed(endurance):
    captures, restores = endurance['backup_captures'], endurance['backup_restores']
    if not isinstance(captures, list) or not isinstance(restores, list) or len(captures) != 2 or len(restores) != 2:
        return False
    for trial in captures + restores:
        seconds = trial['seconds']
        if type(seconds) not in (int, float) or not 0 <= seconds < float('inf'):
            return False
    for capture, restore, interrupted, versions in zip(captures, restores, (False, True), (3, 0)):
        if (capture['interrupted'] is not interrupted or restore['rejected'] is not interrupted
                or type(restore['restored_versions']) is not int or restore['restored_versions'] != versions):
            return False

    # The producer assigns each complete wave to exactly one window.
    windows = endurance['backup_overlap']
    if set(windows) != {'capture', 'restore', 'ordinary'}:
        return False
    remaining = {route: item['requests'] for route, item in endurance['measurements'].items()}
    for window in windows.values():
        if not window or window.keys() - remaining.keys():
            return False
        requests = 0
        for route, item in window.items():
            count = item['requests']
            if not measurement(item, count, '201' if route == 'create' else '200'):
                return False
            requests += count
            remaining[route] -= count
        if requests % endurance['concurrent_http_sessions']:
            return False
    return not any(remaining.values())


def extended_routes_passed(endurance, waves):
    """Reconcile the 50-client schedule independently of the reported totals."""
    routes = endurance['measurements']
    # Client 47 switches from reporting to compiling when the edition is
    # ready, no later than halfway. The final wave is odd. Four recipients
    # replace one listing, two date filters and one report on each even wave.
    compiled = routes['compile']['requests']
    if not waves // 2 <= compiled <= waves:
        return False
    delivery_waves = compiled // 2
    exports = waves // 12  # Client 49 replaces custody every twelfth wave.
    expected = {
        'listing': 12 * waves - delivery_waves,
        'date_filter': 16 * waves - 2 * delivery_waves,
        'report': 16 * waves - compiled - delivery_waves,
        'create': 5 * waves,
        'compile': compiled,
        'publication_download': 4 * delivery_waves,
        'workbook_export': exports,
        'custody': waves - exports,
    }
    return (routes.keys() == expected.keys()
            and all(routes[key]['requests'] == count for key, count in expected.items())
            and endurance['maximum_transfer']['requests'] == compiled // 6)


def queue_population_passed(measured, pressure, components):
    """Reconcile queue attribution with the full controlled read population."""
    count = measured['requests']
    for value in (pressure['requests'], pressure['observed'], components['paired']):
        if type(value) is not int or value != count:
            return False
    if (pressure['budget_ms'] != measured['budget_p95_ms']
            or pressure['budget_met'] is not True
            or type(pressure['p95_ms']) not in (int, float)
            or pressure['p95_ms'] != measured['p95_ms']):
        return False
    # The producer uses nearest-rank p95. A passing population can have
    # at most floor(N/20) requests at or above the strict time limit.
    slow = pressure['wall_at_or_over']
    known = pressure['queue_known_for_slow']
    if type(slow) is not int or not 0 <= slow <= count // 20 or type(known) is not int or known != slow:
        return False
    for key in ('queue_alone_at_or_over', 'remainder_at_or_over'):
        value = pressure[key]
        if slow == 0:
            if value is not None:
                return False
        elif type(value) is not int or not 0 <= value <= slow:
            return False
    # Each component is bounded by its wall time. The two percentiles may
    # belong to different requests, so their sum is not a valid check.
    for key in ('queue_p95_ms', 'nonqueue_p95_ms'):
        value = components[key]
        if type(value) not in (int, float) or not 0 <= value <= measured['p95_ms']:
            return False
    return True


def slow_read_attribution_passed(measured, pressure, breakdown):
    """Reconcile the disjoint time-share classifications with measured slow reads."""
    fields = ('outside_wsgi_majority', 'sql_majority', 'wsgi_non_sql_majority',
              'no_majority', 'unknown')
    if (type(breakdown['budget_ms']) is not int
            or breakdown['budget_ms'] != measured['budget_p95_ms']
            or type(breakdown['at_or_over']) is not int
            or breakdown['at_or_over'] != pressure['wall_at_or_over']):
        return False
    counts = [breakdown[key] for key in fields]
    return (all(type(value) is int and value >= 0 for value in counts)
            and sum(counts) == breakdown['at_or_over'])


def read_diagnostics_passed(section):
    diagnostics = section['diagnostics']
    latency = diagnostics['report_latency']
    matched = latency['matched_reads']
    for route in ('listing', 'date_filter', 'report'):
        measured = section['measurements'][route]
        if not queue_population_passed(measured, latency['queue_pressure'][route],
                                       latency['queue_components'][route]):
            return False
        observed = diagnostics['request_p95'][route]
        if not slow_read_attribution_passed(measured, latency['queue_pressure'][route],
                                            observed['slow_read_breakdown']):
            return False
        sample = observed['p95_request']
        if (type(observed['requests_observed']) is not int
                or observed['requests_observed'] != measured['requests']
                or observed['wall-ms'] != measured['p95_ms']
                or sample['wall-ms'] != measured['p95_ms']
                or matched[route] != sample):
            return False
        # Component percentiles may come from different requests. Only the
        # selected wall-time observation must agree with the paired sample.
        fields = ('wall-ms', 'worker-queue-ms', 'sql-ms')
        if route == 'report':
            fields += ('directory-lock-acquire-ms', 'directory-lock-hold-ms')
        for record in (observed, sample, matched[route]):
            for key in fields:
                value = record.get(key)
                if type(value) not in (int, float) or not 0 <= value < float('inf'):
                    return False
                # Lock and SQL timings can overlap. Bound each individually
                # only for the same request, never sum independent percentiles.
                if record is not observed and value > record['wall-ms']:
                    return False
    return True


def https_passed(report, transport):
    counts = transport['counts']
    workers = report['executor_distribution']['workers']
    populations = transport['timings']
    if not (counts.get('errors', 0) == 0 and
            type(counts['served']) is int and counts['served'] >= 1200 and
            0 < counts['downstream_reused'] < counts['served'] and
            0 < counts['upstream_reused'] < counts['served'] and
            len(workers) == 4 and sum(row['http_reused_dispatches'] for row in workers) > 0):
        return False
    for name, size in (('reused', counts['upstream_reused']), ('first', counts['served'] - counts['upstream_reused'])):
        for metric in ('admission_ms', 'upstream_first_byte_ms'):
            values = populations[name][metric]
            if len(values) != size or not all(type(v) in (int, float) and 0 <= v < float('inf') for v in values):
                return False
    legacy = report['legacy_diagnostics']
    populations = (legacy['request_p95'], legacy['mixed_request_p95'],
                   report['publication_endurance']['diagnostics']['request_p95'])
    for suffix in ('_upstream_first', '_upstream_reused'):
        if not any(route.endswith(suffix) and metrics['requests_observed'] > 0
                   and all(0 <= metrics[key] < float('inf') for key in
                           ('wall-ms', 'sql-ms', 'worker-queue-ms', 'proxy-admission-ms'))
                   for population in populations for route, metrics in population.items()):
            return False
    return True


def report_passed(report, workload, exit_code, transport=None):
    try:
        if (type(exit_code) is not int or not evaluate_scale(report, workload['source_commit'], exit_code)
                or report['server_exit_before_cleanup'] is not None
                or report['server']['affinity_cpu_count'] != 4
                or report['server']['conn_max_age_seconds'] != 60
                or report['gin_index']['mode'] != 'off'
                or report.get('exploratory_comparison') or report['server'].get('exploratory_layout')):
            return False
        if not workload['matched_comparison'] and report['server']['maximum_persistent_web_connections'] != 16:
            return False
        counts = report['mixed']['reconciliation']
        if any(counts[key] != 50 for key in ('created', 'creation_audits', 'distinct_creation_titles',
                                            'verified', 'verification_history', 'verification_audits')):
            return False
        if counts['final_occurrences'] != 50652:
            return False
        duration = workload['duration_seconds']
        if not duration:
            return 'publication_endurance' not in report and 'publication_mixed' not in report
        burst = report['publication_mixed']
        endurance = report['publication_endurance']
        waves = duration // 5
        for section, count in ((burst, 600), (endurance, waves * 50)):
            if (not section_passed(section) or not measured_routes(section)
                    or section['concurrent_http_sessions'] != 50
                    or sum(item['requests'] for item in section['measurements'].values()) != count):
                return False
        if (endurance['requested_duration_seconds'] != duration
                or not duration <= endurance['duration_seconds'] < float('inf')
                or endurance['waves'] != waves or endurance['waves_completed'] != waves
                or endurance['interval_seconds'] != 5
                or endurance['write_count'] != waves * 5
                or endurance['measurements']['create']['requests'] != endurance['write_count']
                or endurance['measurements']['publication_download']['requests'] != endurance['download_count']):
            return False
        if duration > 120:
            if not extended_routes_passed(endurance, waves):
                return False
            transfer = endurance['maximum_transfer']
            count = transfer['requests']
            if (not measurement(transfer, count, '200') or count < duration // 60
                    or transfer['verified_bytes'] != count * COUNT_64_MIB):
                return False
        if workload['lane'] != 'original-120s':
            if not read_diagnostics_passed(burst) or not read_diagnostics_passed(endurance):
                return False
            if duration == 3600 and (endurance['write_count'], endurance['download_count'], count) != (3600, 1436, 119):
                return False
        if workload['backup_overlap']:
            if not backup_overlap_passed(endurance):
                return False
        elif 'backup_overlap' in endurance:
            return False
        return not workload['private_https'] or https_passed(report, transport)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def verify_bundle(root, commit, source=None):
    """Recompute suite acceptance from evidence. Comparison and partial bundles cannot qualify."""
    try:
        checksums = {}
        index_file = root / 'SHA256SUMS'
        if index_file.is_symlink() or not index_file.is_file():
            return False
        for line in index_file.read_text().splitlines():
            value, name = line.split('  ', 1)
            if (not re.fullmatch(r'[0-9a-f]{64}', value) or not re.fullmatch(r'[a-zA-Z0-9.-]+', name)
                    or name in ('.', '..', 'SHA256SUMS') or name in checksums):
                return False
            checksums[name] = value
        if {item.name for item in root.iterdir()} != {*checksums, 'SHA256SUMS'}:
            return False
        identities = set()
        for name, value in checksums.items():
            path = root / name
            if path.is_symlink() or not path.is_file() or digest(path) != value:
                return False
            info = path.stat()
            identity = (info.st_dev, info.st_ino)
            if identity in identities:
                return False
            identities.add(identity)
        summary = read_json(root / 'summary.json')
        expected = plan(commit, 'suite')
        if (summary['schema'] != 2 or summary['mode'] != 'suite' or summary['source_commit'] != commit
                or summary['environment'] != 'controlled-linux-docker' or summary['cpu_count'] != 4
                or summary['preflight_blockers'] != [] or summary['docker_engine_cpus'] < 4
                or summary['docker_engine_memory_bytes'] < 12 * 1024**3
                or summary['status'] != 'pass' or summary['workloads'] != expected
                or len(summary['results']) != len(expected)
                or not IMAGE.fullmatch(summary['postgres_image_id'])
                or not IMAGE.fullmatch(summary['app_images'][commit])
                or not IMAGE.fullmatch(summary['renderer_images'][commit])
                or not runtime_matches(summary, source if source is not None else source_inputs(commit))):
            return False
        scale_runs, hours = [], []
        hour_log_digests = set()
        for index, (workload, result) in enumerate(zip(expected, summary['results']), 1):
            if (result['workload'] != workload or result['status'] != 'pass' or result['replicate'] != index
                    or result['oom_killed'] is not False or result.get('cleanup_failed')
                    or (workload['duration_seconds'] and len(result['renderer_snapshots']) < 4)):
                return False
            for phase in ('before', 'after'):
                for name, memory in (('app', 4), ('db', 2)):
                    if not valid_snapshot(result[phase][name], summary['cpuset'], memory, 4):
                        return False
            for renderer in result.get('renderer_snapshots', []):
                if not valid_snapshot(renderer, summary['cpuset'], 2, 2):
                    return False
            prefix = f'run-{index}'
            if f'{prefix}.log' not in checksums:
                return False
            report = read_json(root / f'{prefix}.json')
            transport = read_json(root / f'{prefix}-https.json') if workload['private_https'] else None
            if not report_passed(report, workload, result['exit_code'], transport):
                return False
            # Compare parsed measurements, independent of file names, formatting
            # and metadata. An hour can be copied into a different scale run.
            if workload['lane'] in SCALE_LANES:
                readings = (report['measurements'], report['mixed']['measurements'])
                if readings in scale_runs:
                    return False
                scale_runs.append(readings)
            elif workload['duration_seconds'] == 3600:
                readings = report['publication_endurance']['measurements']
                log_digest = checksums[f'{prefix}.log']
                if readings in hours or log_digest in hour_log_digests:
                    return False
                hours.append(readings)
                hour_log_digests.add(log_digest)
        return True
    except (OSError, KeyError, TypeError, ValueError, AttributeError, subprocess.SubprocessError):
        return False


def cpus(value):
    result = set()
    for group in value.split(','):
        first, _, last = group.partition('-')
        start, end = int(first), int(last or first)
        if not 0 <= end - start < 4:
            raise ValueError('Unexpected CPU range')
        result.update(range(start, end + 1))
    return result


def valid_snapshot(data, cpuset, memory_gib, cpu_count):
    quota, period = map(int, data['cpu.max'].split())
    memory = memory_gib * 1024**3
    groups = data['host_cgroup_limits']
    leaf = max(groups, key=len)
    return (len(cpus(cpuset)) == 4 and cpus(data['cpuset.cpus.effective']) == cpus(cpuset)
            and period > 0 and quota == period * cpu_count and data['memory.swap.max'] == '0'
            and int(data['memory.max']) == memory
            and leaf != '.' and groups[leaf].get('cpu.max') == data['cpu.max']
            and groups[leaf].get('memory.max') == data['memory.max']
            and valid_ancestor_limits({name: controls for name, controls in groups.items() if name != leaf},
                                      4, 12 * 1024**3)
            and dict(line.split() for line in data['memory.events'].splitlines()).get('oom_kill') == '0')


def valid_ancestor_limits(limits, cpu_count, memory):
    if '.' not in limits:
        return False
    for controls in limits.values():
        quota, period = controls.get('cpu.max', 'max 100000').split()
        mem = controls.get('memory.max', 'max')
        if int(period) <= 0 or (quota != 'max' and int(quota) < cpu_count * int(period)):
            return False
        if mem != 'max' and int(mem) < memory:
            return False
    return True
