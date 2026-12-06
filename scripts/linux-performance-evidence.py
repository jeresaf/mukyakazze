"""Workload plans and fail-closed evidence validation for Phase 07E-R3."""
import hashlib
import json
from pathlib import Path
import re
import runpy

BASELINE = '876c67c556342eed5f9be38735cb7f799e27d87a'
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


def section_passed(section):
    return section['correctness_passed'] is True and section['latency_targets_met'] is True


def measurement(value, count, status):
    return (type(count) is int and count > 0 and value['requests'] == count
            and value['statuses'] == {status: count}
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
            transfer = endurance['maximum_transfer']
            count = transfer['requests']
            if (not measurement(transfer, count, '200') or count < duration // 60
                    or transfer['verified_bytes'] != count * COUNT_64_MIB):
                return False
        if workload['lane'] != 'original-120s':
            report_diagnostics = endurance['diagnostics']['request_p95']['report']
            if not all(0 <= report_diagnostics[key] < float('inf') for key in (
                'wall-ms', 'worker-queue-ms', 'sql-ms', 'directory-lock-acquire-ms', 'directory-lock-hold-ms',
            )):
                return False
            if duration == 3600 and (endurance['write_count'], endurance['download_count'], count) != (3600, 1436, 119):
                return False
        if workload['backup_overlap']:
            captures, restores = endurance['backup_captures'], endurance['backup_restores']
            if ([value['interrupted'] for value in captures] != [False, True]
                    or [value['rejected'] for value in restores] != [False, True]
                    or [value['restored_versions'] for value in restores] != [3, 0]
                    or set(endurance['backup_overlap']) != {'capture', 'restore', 'ordinary'}
                    or not all(endurance['backup_overlap'].values())):
                return False
        elif 'backup_overlap' in endurance:
            return False
        return not workload['private_https'] or https_passed(report, transport)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def verify_bundle(root, commit):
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
        for name, value in checksums.items():
            path = root / name
            if path.is_symlink() or not path.is_file() or digest(path) != value:
                return False
        summary = read_json(root / 'summary.json')
        expected = plan(commit, 'suite')
        if (summary['schema'] != 1 or summary['mode'] != 'suite' or summary['source_commit'] != commit
                or summary['environment'] != 'controlled-linux-docker' or summary['cpu_count'] != 4
                or summary['preflight_blockers'] != [] or summary['docker_engine_cpus'] < 4
                or summary['docker_engine_memory_bytes'] < 12 * 1024**3
                or summary['status'] != 'pass' or summary['workloads'] != expected
                or len(summary['results']) != len(expected)
                or not IMAGE.fullmatch(summary['postgres_image_id'])
                or not IMAGE.fullmatch(summary['app_images'][commit])
                or not IMAGE.fullmatch(summary['renderer_images'][commit])):
            return False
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
        return True
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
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
    return (len(cpus(cpuset)) == 4 and cpus(data['cpuset.cpus.effective']) == cpus(cpuset)
            and period > 0 and quota == period * cpu_count and data['memory.swap.max'] == '0'
            and int(data['memory.max']) == memory_gib * 1024**3
            and dict(line.split() for line in data['memory.events'].splitlines()).get('oom_kill') == '0')
