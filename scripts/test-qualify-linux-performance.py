"""Resource, orchestration and evidence tests. Fixtures are never qualification evidence."""
from contextlib import contextmanager
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
runner = load(HERE / 'qualify-linux-performance.py')
evidence = load(HERE / 'linux-performance-evidence.py')
bridge = load(HERE / 'linux-performance-bridge.py')
https = load(HERE.parent / 'backend' / 'performance_https.py')
packager = load(HERE / 'package-linux-qualification.py')
COMMIT = 'a' * 40
IMAGE = 'sha256:' + 'b' * 64


def snapshot(memory=4, cpu_count=4):
    limits = {'cpu.max': f'{cpu_count * 100000} 100000', 'memory.max': str(memory * runner.GIB)}
    return {**limits, 'cpuset.cpus.effective': '0-3', 'memory.swap.max': '0', 'memory.events': 'oom_kill 0',
            'host_cgroup_limits': {'docker.scope': limits, '.': {}}}


def measure(count, status='200', budget=None):
    return {'requests': count, 'statuses': {status: count}, 'p95_ms': 100,
            'budget_p95_ms': budget, 'budget_met': True}


def publication_section(measurements):
    return {'correctness_passed': True, 'latency_targets_met': True, 'concurrent_http_sessions': 50,
            'measurements': measurements}


def fixture(arm):
    reads = ('statistics', 'listing', 'search', 'date_filter', 'report')
    result = {'source_commit': arm['source_commit'], 'profile': 'scale', 'concurrent_sessions': 50,
              'seed_occurrences': 50000, 'correctness_passed': True, 'latency_targets_met': True,
              'server_exit_before_cleanup': None, 'gin_index': {'mode': 'off'},
              'server': {'configuration': '4x4', 'workers': 4, 'threads_per_worker': 4,
                         'conn_max_age_seconds': 60, 'affinity_cpu_count': 4,
                         'maximum_persistent_web_connections': 16},
              'measurements': {**{r: measure(100, budget=500) for r in reads},
                               'create': measure(50, '201', 1000)},
              'mixed': {'correctness_passed': True, 'latency_targets_met': True, 'expected_requests': 350,
                        'waves_completed': 7,
                        'measurements': {**{r: measure(50, budget=500) for r in reads},
                                         'create': measure(50, '201', 1000), 'verify': measure(50, budget=1000)},
                        'reconciliation': {**dict.fromkeys(('created', 'creation_audits', 'distinct_creation_titles',
                                                           'verified', 'verification_history', 'verification_audits'), 50),
                                           'final_occurrences': 50652}}}
    duration = arm['duration_seconds']
    if not duration:
        return result
    result['publication_mixed'] = publication_section({
        'listing': measure(180, budget=500), 'date_filter': measure(156, budget=500),
        'report': measure(156, budget=500), 'create': measure(48, '201', 1000),
        'publication_download': measure(48), 'custody': measure(12),
    })
    waves = duration // 5
    downloads = {120: 44, 900: 356, 3600: 1436}[duration]
    writes = waves * 5
    endurance = publication_section({
        'listing': measure(waves * 10, budget=500), 'date_filter': measure(waves * 10, budget=500),
        'report': measure(waves * 24 - downloads, budget=500), 'create': measure(writes, '201', 1000),
        'publication_download': measure(downloads), 'custody': measure(waves),
    })
    if duration > 120:
        # Synthetic edition becomes available at wave 1.
        endurance['measurements'].update(
            listing=measure(waves * 12 - downloads // 4, budget=500),
            date_filter=measure(waves * 16 - downloads // 2, budget=500),
            report=measure(waves * 16 - downloads // 4 - (waves - 1), budget=500),
            compile=measure(waves - 1), workbook_export=measure(waves // 12),
            custody=measure(waves - waves // 12))
    endurance.update(requested_duration_seconds=duration, duration_seconds=duration, interval_seconds=5,
                     waves_completed=waves, waves=waves, write_count=writes, download_count=downloads)
    for section in (result['publication_mixed'], endurance):
        section['diagnostics'] = {'request_p95': {}, 'report_latency': {'matched_reads': {}}}
        for route in ('listing', 'date_filter', 'report'):
            measurement = section['measurements'][route]
            sample = {'wall-ms': measurement['p95_ms'], 'worker-queue-ms': 12, 'sql-ms': 5,
                      'directory-lock-acquire-ms': 2, 'directory-lock-hold-ms': 1}
            section['diagnostics']['request_p95'][route] = {
                **sample, 'sql-ms': 9, 'requests_observed': measurement['requests'], 'p95_request': sample}
            section['diagnostics']['request_p95'][route]['slow_read_breakdown'] = {
                'budget_ms': measurement['budget_p95_ms'], 'at_or_over': 0,
                'outside_wsgi_majority': 0, 'sql_majority': 0, 'wsgi_non_sql_majority': 0,
                'no_majority': 0, 'unknown': 0,
            }
            latency = section['diagnostics']['report_latency']
            latency['matched_reads'][route] = sample.copy()
            count = measurement['requests']
            latency.setdefault('queue_pressure', {})[route] = {
                'requests': count, 'observed': count, 'budget_ms': measurement['budget_p95_ms'],
                'p95_ms': measurement['p95_ms'], 'budget_met': True, 'wall_at_or_over': 0,
                'queue_known_for_slow': 0, 'queue_alone_at_or_over': None, 'remainder_at_or_over': None,
            }
            latency.setdefault('queue_components', {})[route] = {
                'paired': count, 'queue_p95_ms': 12, 'nonqueue_p95_ms': 88,
            }
    if duration > 120:
        count = 119 if duration == 3600 else 29
        endurance['maximum_transfer'] = {**measure(count), 'verified_bytes': count * 64 * 1024**2}
    if arm['backup_overlap']:
        # Two waves each during capture and restore, with the rest outside both.
        counts = dict(listing=20, date_filter=20, report=44, create=10, publication_download=4, custody=2)
        windows = {}
        for label in ('capture', 'restore', 'ordinary'):
            windows[label] = {
                route: measure(item['requests'] - 2 * counts[route] if label == 'ordinary' else counts[route],
                               '201' if route == 'create' else '200')
                for route, item in endurance['measurements'].items()
            }
        endurance.update(backup_captures=[{'interrupted': False, 'seconds': 1.2},
                                          {'interrupted': True, 'seconds': 0.5}],
                         backup_restores=[{'rejected': False, 'restored_versions': 3, 'seconds': 1},
                                          {'rejected': True, 'restored_versions': 0, 'seconds': 0.1}],
                         backup_overlap=windows)
    if arm['private_https']:
        result['executor_distribution'] = {'workers': [{'http_reused_dispatches': 300}] * 4}
        result['legacy_diagnostics'] = {'request_p95': {
            f'listing_upstream_{kind}': {
                'requests_observed': 4, **dict.fromkeys(('wall-ms', 'sql-ms', 'worker-queue-ms', 'proxy-admission-ms'), 1)
            } for kind in ('first', 'reused')}, 'mixed_request_p95': {}}
    result['publication_endurance'] = endurance
    return result


def transport():
    return {'counts': {'served': 1200, 'downstream_reused': 600, 'upstream_reused': 600},
            'timings': {key: {'admission_ms': [1] * 600, 'upstream_first_byte_ms': [1] * 600}
                        for key in ('first', 'reused')}}


class PairedLatencyOutcomeTests(unittest.TestCase):
    def test_candidate_outcome_and_annotation(self):
        runner_path = HERE.parent / "deploy" / "recovery" / "pair-phase07er.sh"
        formatter = runner_path.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        labels = ("baseline-first", "candidate-second", "candidate-first", "baseline-second")
        environment = dict(os.environ, **{key: "fixture" for key in (
            "BASELINE_TREE", "BASELINE_SECURITY_PATCH", "CANDIDATE_TREE",
            "POSTGRES_IMAGE", "RENDERER_IMAGE", "REQUIREMENTS_SHA256",
        )})
        cases = ((False, None), (True, None), (True, "missing"), (True, "wrong_budget"),
                 (True, "wrong_pass"), (True, "nonfinite"), (True, "nonboolean"))
        for candidate_passed, invalid_evidence in cases:
            with self.subTest(candidate_passed=candidate_passed, invalid_evidence=invalid_evidence), \
                    tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for label in labels:
                    is_candidate = label.startswith("candidate-")
                    sections = {}
                    for group in ("standalone", "mixed", "publication_mixed", "publication_endurance"):
                        if group != "publication_mixed":
                            passed = True
                        elif not is_candidate:
                            passed = False
                        else:
                            passed = candidate_passed or label == "candidate-first"
                        sections[group] = {
                            "correctness_passed": True,
                            "latency_targets_met": passed,
                            "measurements": {"report": {
                                "p95_ms": 481.46 if passed else 516.93,
                                "budget_p95_ms": 500, "budget_met": passed,
                            }, "date_filter": {
                                "p95_ms": 300.0, "budget_p95_ms": 500, "budget_met": True,
                            }},
                            "diagnostics": {"report_latency": {}},
                            "requested_duration_seconds": 120,
                        }
                    if label == "candidate-second":
                        measurements = sections["mixed"]["measurements"]
                        if invalid_evidence == "missing":
                            del measurements["date_filter"]
                        elif invalid_evidence == "wrong_budget":
                            measurements["date_filter"]["budget_p95_ms"] = 501
                        elif invalid_evidence == "wrong_pass":
                            measurements["date_filter"]["p95_ms"] = 516.93
                        elif invalid_evidence == "nonfinite":
                            measurements["date_filter"]["p95_ms"] = float("nan")
                        elif invalid_evidence == "nonboolean":
                            measurements["date_filter"]["budget_met"] = "true"
                        else:
                            # A passing raw observation can round up to exactly 500.
                            measurements["date_filter"]["p95_ms"] = 500
                    report = sections.pop("standalone") | sections | {
                        "source_commit": "candidate" if is_candidate else "baseline",
                        "seed_occurrences": 50_000, "concurrent_sessions": 50,
                        "server": {"configuration": "4x4"},
                    }
                    (root / f"{label}.json").write_text(json.dumps(report))
                    (root / f"{label}.exit").write_text("0\n")
                result = subprocess.run(
                    [sys.executable, "-", directory, "baseline", "candidate"],
                    input=formatter, text=True, capture_output=True, env=environment,
                )
                if invalid_evidence:
                    self.assertNotEqual(result.returncode, 0)
                    detail = ("missing date_filter evidence" if invalid_evidence in ("missing", "wrong_budget")
                              else "inconsistent date_filter latency evidence")
                    self.assertIn(f"candidate-second mixed: {detail}", result.stderr)
                    self.assertFalse((root / "summary.json").exists())
                    continue
                result.check_returncode()
                summary = json.loads((root / "summary.json").read_text())
                self.assertIs(summary["candidate_latency_targets_met"], candidate_passed)
                self.assertFalse(summary["latency_gates"]["baseline-first"]["publication_mixed"][
                    "latency_targets_met"])
                warnings = [line for line in result.stdout.splitlines() if line.startswith("::warning")]
                if candidate_passed:
                    self.assertEqual(warnings, [])
                else:
                    self.assertEqual(len(warnings), 1)
                    self.assertIn("candidate-second publication_mixed: report p95 516.93 ms (limit 500 ms)",
                                  warnings[0])


class ResourceTests(unittest.TestCase):
    def test_nested_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            child = root / 'service' / 'subgroup'
            child.mkdir(parents=True)
            membership = root / 'membership'
            membership.write_text('0::/service/subgroup\n')
            (child / 'cpu.max').write_text('max 100000\n')
            (child.parent / 'cpu.max').write_text('300000 100000\n')
            (root / 'memory.max').write_text(str(7 * runner.GIB))
            limits = runner.host_cgroup_limits(root, membership)
            self.assertEqual(set(limits), {'.', 'service', 'service/subgroup'})
            with self.assertRaisesRegex(RuntimeError, 'service CPU quota'):
                runner.check_host_cgroup_limits(limits)
            limits['service']['cpu.max'] = '400000 100000'
            with self.assertRaisesRegex(RuntimeError, 'memory limit'):
                runner.check_host_cgroup_limits(limits)
            limits['.']['memory.max'] = 'max'
            runner.check_host_cgroup_limits(limits)

    def test_unsupported_cgroup_and_platform(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            membership = root / 'membership'
            membership.write_text('2:cpu:/legacy\n')
            with self.assertRaisesRegex(RuntimeError, 'cgroup v2'):
                runner.host_cgroup_limits(root, membership)
            membership.write_text('0::/invisible\n')
            with self.assertRaisesRegex(RuntimeError, 'not visible'):
                runner.host_cgroup_limits(root, membership)
        with patch.object(runner.platform, 'system', return_value='Windows'):
            with self.assertRaisesRegex(RuntimeError, 'requires Linux'):
                runner.preflight({}, '0-3', Path('/tmp'), runner.FULL_MEMORY)

    def test_effective_container_cpu_memory_and_swap(self):
        expected = snapshot()
        hierarchy = expected.pop('host_cgroup_limits')
        data = dict.fromkeys(runner.CGROUP_FILES, '') | expected
        with (patch.object(runner, 'docker', side_effect=lambda *args: '123' if args[0] == 'inspect' else ''.join(
                f'@@{key}\n{value}\n' for key, value in data.items())),
              patch.object(runner, 'host_cgroup_limits', return_value=hierarchy)):
            self.assertEqual(runner.container_snapshot('app', '0,1,2,3', 4 * runner.GIB),
                             {**data, 'host_cgroup_limits': hierarchy})
            for key, value, message in (
                ('cpuset.cpus.effective', '0-1', 'cgroup allocation'),
                ('cpu.max', '300000 100000', 'CPU quota'),
                ('cpu.max', 'max 100000', 'CPU quota'),
                ('memory.max', str(3 * runner.GIB), 'cgroup allocation'),
                ('memory.swap.max', 'max', 'swap is enabled'),
            ):
                with self.subTest(key=key, value=value), patch.dict(data, {key: value}):
                    with self.assertRaisesRegex(RuntimeError, message):
                        runner.container_snapshot('app', '0-3', 4 * runner.GIB)
            with patch.dict(hierarchy['.'], {'memory.max': str(11 * runner.GIB)}):
                with self.assertRaisesRegex(RuntimeError, 'below 12 GiB'):
                    runner.container_snapshot('app', '0-3', 4 * runner.GIB, shared_memory=12 * runner.GIB)

    def test_two_cpu_preflight_reports_boundary(self):
        readings = {'/sys/devices/system/cpu/online': '0-1', '/proc/meminfo': 'MemTotal: 1900000 kB\n'}
        with (patch.object(runner, 'host_pressure', return_value={}),
              patch.object(runner, 'host_cgroup_limits', return_value={'.': {'cpu.max': 'max 100000'}}),
              patch.object(Path, 'read_text', lambda path: readings[str(path)]),
              patch.object(runner, 'engine_info', side_effect=RuntimeError('Docker socket inaccessible'))):
            data = {'host_affinity': [0, 1], 'host_free_storage_bytes': 45 * runner.GIB}
            with self.assertRaisesRegex(RuntimeError, 'Linux kernel exposes 2 online CPUs'):
                runner.preflight(data, '0-3', Path('/tmp/evidence'), runner.FULL_MEMORY)
            self.assertEqual(len(data['preflight_blockers']), 3)


class EvidenceTests(unittest.TestCase):
    def test_plan_and_environment(self):
        arms = evidence.plan(COMMIT, 'suite')
        self.assertEqual([arm['lane'] for arm in arms], list(evidence.SUITE))
        self.assertEqual([arm['source_commit'] for arm in evidence.plan(COMMIT, 'compare')],
                         [evidence.BASELINE, COMMIT, COMMIT, evidence.BASELINE])
        root = Path('/tmp/synthetic-arm')
        for arm in arms:
            env = runner.workload_environment(arm, 'fixture-password', root, IMAGE)
            self.assertEqual(env['PERF_SERVER_CONFIG'], '4x4')
            self.assertEqual(env['GITHUB_SHA'], COMMIT)
            self.assertEqual('PERF_DR_BACKUP' in env, arm['backup_overlap'])
            self.assertEqual('TRUST_HTTPS_PROXY' in env, arm['private_https'])
            if arm['duration_seconds']:
                self.assertEqual(int(env['PERF_OPS_DURATION']), arm['duration_seconds'])

    def test_backup_overlap_reconciles_each_route_and_trial(self):
        arm = evidence.definition('backup-overlap', COMMIT)
        for case in ('empty', 'shift', 'partial_wave', 'status', 'latency', 'seconds',
                     'interrupted', 'rejected', 'versions', 'boolean_count'):
            with self.subTest(case=case):
                report = fixture(arm)
                self.assertTrue(evidence.report_passed(report, arm, 0))
                data = report['publication_endurance']
                windows = data['backup_overlap']
                capture = windows['capture']
                if case == 'empty':
                    windows['ordinary'] = {'report': {}}
                elif case == 'shift':
                    capture.update(report=measure(43), listing=measure(21))
                elif case == 'partial_wave':
                    capture['report'] = measure(43)
                    windows['restore']['report'] = measure(45)
                elif case == 'status':
                    capture['create']['statuses'] = {'200': 10}
                elif case == 'latency':
                    windows['restore']['report']['p95_ms'] = float('nan')
                elif case == 'seconds':
                    data['backup_captures'][1]['seconds'] = -1
                elif case == 'interrupted':
                    data['backup_captures'][0]['interrupted'] = 0
                elif case == 'rejected':
                    data['backup_restores'][1]['rejected'] = 1
                elif case == 'versions':
                    data['backup_restores'][1]['restored_versions'] = False
                elif case == 'boolean_count':
                    capture.update(custody=measure(1), listing=measure(21))
                    capture['custody']['statuses']['200'] = True
                    windows['restore'].update(custody=measure(3), listing=measure(19))
                self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_endurance_diagnostics_match_measured_reads(self):
        arm = evidence.definition('endurance-60m-2', COMMIT)
        for route in ('listing', 'date_filter', 'report'):
            for case in ('count', 'aggregate', 'sample', 'missing', 'different_queue', 'boolean'):
                with self.subTest(route=route, case=case):
                    report = fixture(arm)
                    self.assertTrue(evidence.report_passed(report, arm, 0))
                    diagnostics = report['publication_endurance']['diagnostics']
                    observed = diagnostics['request_p95'][route]
                    matched = diagnostics['report_latency']['matched_reads']
                    if case == 'count':
                        observed['requests_observed'] -= 1
                    elif case == 'aggregate':
                        observed['wall-ms'] += 1
                    elif case == 'sample':
                        observed['p95_request']['wall-ms'] += 1
                        matched[route]['wall-ms'] += 1
                    elif case == 'missing':
                        matched[route] = None
                    elif case == 'different_queue':
                        matched[route]['worker-queue-ms'] += 1
                    elif case == 'boolean':
                        observed['sql-ms'] = True
                    self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_paired_read_timings_reject_impossible_or_missing_components(self):
        arm = evidence.definition('endurance-60m-1', COMMIT)
        for route in ('listing', 'date_filter', 'report'):
            for field in ('worker-queue-ms', 'sql-ms'):
                with self.subTest(route=route, field=field):
                    report = fixture(arm)
                    diagnostics = report['publication_endurance']['diagnostics']
                    sample = diagnostics['request_p95'][route]['p95_request']
                    sample[field] = sample['wall-ms'] + 1
                    diagnostics['report_latency']['matched_reads'][route] = sample.copy()
                    self.assertFalse(evidence.report_passed(report, arm, 0))

        for field in ('directory-lock-acquire-ms', 'directory-lock-hold-ms'):
            for value in (None, True, -1, float('nan'), 101):
                with self.subTest(field=field, value=value):
                    report = fixture(arm)
                    diagnostics = report['publication_endurance']['diagnostics']
                    sample = diagnostics['request_p95']['report']['p95_request']
                    if value is None:
                        del sample[field]
                    else:
                        sample[field] = value
                    diagnostics['report_latency']['matched_reads']['report'] = sample.copy()
                    self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_queue_populations_match_controlled_reads(self):
        arm = evidence.definition('endurance-60m-2', COMMIT)
        for route in ('listing', 'date_filter', 'report'):
            report = fixture(arm)
            latency = report['publication_endurance']['diagnostics']['report_latency']
            pressure = latency['queue_pressure'][route]
            components = latency['queue_components'][route]
            pressure.update(wall_at_or_over=2, queue_known_for_slow=2,
                            queue_alone_at_or_over=1, remainder_at_or_over=0)
            report['publication_endurance']['diagnostics']['request_p95'][route][
                'slow_read_breakdown'].update(at_or_over=2, outside_wsgi_majority=2)
            self.assertTrue(evidence.report_passed(report, arm, 0))
            for group, changes in [
                (pressure, {'requests': 1, 'observed': 1, 'budget_ms': 501, 'budget_met': 1,
                            'p95_ms': 99, 'wall_at_or_over': 3, 'queue_known_for_slow': 1,
                            'queue_alone_at_or_over': True, 'remainder_at_or_over': 3}),
                (components, {'paired': 1, 'queue_p95_ms': 101, 'nonqueue_p95_ms': float('nan')}),
            ]:
                for field, value in changes.items():
                    with self.subTest(route=route, field=field):
                        original = group[field]
                        group[field] = value
                        self.assertFalse(evidence.report_passed(report, arm, 0))
                        group[field] = original
            pressure.update(wall_at_or_over=0, queue_known_for_slow=0)
            self.assertFalse(evidence.report_passed(report, arm, 0))
            pressure.update(wall_at_or_over=pressure['requests'], queue_known_for_slow=pressure['requests'])
            self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_slow_read_attribution_reconciles_with_queue_population(self):
        arm = evidence.definition('endurance-15m', COMMIT)
        for section in ('publication_mixed', 'publication_endurance'):
            for route in ('listing', 'date_filter', 'report'):
                report = fixture(arm)
                diagnostics = report[section]['diagnostics']
                pressure = diagnostics['report_latency']['queue_pressure'][route]
                observed = diagnostics['request_p95'][route]
                breakdown = observed['slow_read_breakdown']
                pressure.update(wall_at_or_over=2, queue_known_for_slow=2,
                                queue_alone_at_or_over=1, remainder_at_or_over=0)
                breakdown.update(at_or_over=2, outside_wsgi_majority=1, unknown=1)
                self.assertTrue(evidence.report_passed(report, arm, 0))
                for key, value in (
                        ('budget_ms', 501), ('budget_ms', True),
                        ('at_or_over', 1), ('at_or_over', 2.0),
                        ('outside_wsgi_majority', -1), ('outside_wsgi_majority', True),
                        ('sql_majority', 1), ('wsgi_non_sql_majority', float('nan')),
                        ('no_majority', 3), ('unknown', 0)):
                    with self.subTest(section=section, route=route, field=key, value=value):
                        original = breakdown[key]
                        breakdown[key] = value
                        self.assertFalse(evidence.report_passed(report, arm, 0))
                        breakdown[key] = original
                for key in tuple(breakdown):
                    with self.subTest(section=section, route=route, missing=key):
                        original = breakdown.pop(key)
                        self.assertFalse(evidence.report_passed(report, arm, 0))
                        breakdown[key] = original
                del observed['slow_read_breakdown']
                self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_mixed_queue_nearest_rank_boundary(self):
        arm = evidence.definition('endurance-15m', COMMIT)
        report = fixture(arm)
        latency = report['publication_mixed']['diagnostics']['report_latency']
        pressure = latency['queue_pressure']['report']
        self.assertEqual(pressure['requests'], 156)
        # Rank 149 must be below budget, so seven slow reads are allowed.
        pressure.update(wall_at_or_over=7, queue_known_for_slow=7,
                        queue_alone_at_or_over=2, remainder_at_or_over=1)
        report['publication_mixed']['diagnostics']['request_p95']['report'][
            'slow_read_breakdown'].update(at_or_over=7, outside_wsgi_majority=7)
        self.assertTrue(evidence.report_passed(report, arm, 0))
        pressure.update(wall_at_or_over=8, queue_known_for_slow=8)
        self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_extended_routes_allow_variable_edition_readiness(self):
        # Simulate client choices rather than copying the validator's equations.
        from collections import Counter

        for waves in (180, 720):
            for ready in (0, 1, 2, 5, 6, 7, waves // 2):
                counts = Counter()
                transfers = 0
                for wave in range(waves):
                    for client in range(50):
                        if client == 49:
                            route = 'workbook_export' if wave % 12 == 0 else 'custody'
                        elif client == 47 and wave >= ready:
                            route = 'compile'
                        elif client in (4, 5, 6, 7) and wave >= ready and wave % 2 == 0:
                            route = 'publication_download'
                            transfers += int(client == 4 and wave % 6 == 0)
                        elif client % 12 == 0:
                            route = 'create'
                        else:
                            route = ('listing', 'date_filter', 'report')[client % 3]
                        counts[route] += 1
                section = {'measurements': {k: measure(v) for k, v in counts.items()},
                           'maximum_transfer': measure(transfers)}
                self.assertTrue(evidence.extended_routes_passed(section, waves))
                section['maximum_transfer']['requests'] -= 1
                self.assertFalse(evidence.extended_routes_passed(section, waves))

    def test_extended_routes_cannot_substitute_for_each_other(self):
        for lane in ('endurance-15m', 'endurance-60m-1', 'endurance-60m-2'):
            arm = evidence.definition(lane, COMMIT)
            for source, target in [('workbook_export', 'custody'), ('compile', 'custody'),
                                   ('date_filter', 'report'), ('listing', 'date_filter')]:
                with self.subTest(lane=lane, source=source):
                    report = fixture(arm)
                    self.assertTrue(evidence.report_passed(report, arm, 0))
                    section = report['publication_endurance']
                    routes = section['measurements']
                    for key, delta in ((source, -1), (target, 1)):
                        routes[key]['requests'] += delta
                        routes[key]['statuses']['200'] += delta
                        if key in section['diagnostics']['request_p95']:
                            section['diagnostics']['request_p95'][key]['requests_observed'] += delta
                    self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_hour_exact_populations_and_latency(self):
        arm = evidence.definition('endurance-60m-1', COMMIT)
        report = fixture(arm)
        self.assertTrue(evidence.report_passed(report, arm, 0))
        self.assertFalse(evidence.report_passed(report, arm, 1))
        for key, value in (('download_count', 1435), ('write_count', 3599), ('waves_completed', 719)):
            changed = copy.deepcopy(report)
            changed['publication_endurance'][key] = value
            self.assertFalse(evidence.report_passed(changed, arm, 0))
        changed = copy.deepcopy(report)
        changed['publication_endurance']['maximum_transfer']['verified_bytes'] -= 1
        self.assertFalse(evidence.report_passed(changed, arm, 0))
        report['publication_endurance']['measurements']['report']['p95_ms'] = 500
        self.assertFalse(evidence.report_passed(report, arm, 0))

    def test_bundle_rejects_changed_hash_and_incomplete_workload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            arms = evidence.plan(COMMIT, 'suite')
            results = []
            for index, arm in enumerate(arms, 1):
                report = fixture(arm)
                # Independent runs have distinct latency observations.
                report['mixed']['measurements']['listing']['p95_ms'] += index
                if arm['duration_seconds']:
                    report['publication_endurance']['measurements']['create']['p95_ms'] += index
                runner.write_json(root / f'run-{index}.json', report)
                (root / f'run-{index}.log').write_text(f'unit test fixture {index}\n')
                results.append({'workload': arm, 'replicate': index, 'status': 'pass', 'exit_code': 0,
                                'oom_killed': False, 'before': {'app': snapshot(), 'db': snapshot(2)},
                                'after': {'app': snapshot(), 'db': snapshot(2)},
                                'renderer_snapshots': [snapshot(2, 2)] * 4 if arm['duration_seconds'] else []})
                if arm['private_https']:
                    runner.write_json(root / f'run-{index}-https.json', transport())
            source = {'git_tree': 'c' * 40, 'files_sha256': {'example': 'd' * 64},
                      'python_lock': {'django': '5.2.17'},
                      'npm_lock': {'node_modules/react': '19.1.1'}, 'npm_direct': ['node_modules/react']}
            inventory = {'image': IMAGE, 'os': 'linux', 'architecture': 'amd64',
                         'python': '3.13.4', 'packages': {'django': '5.2.17'}}
            summary = {'schema': 2, 'mode': 'suite', 'status': 'pass', 'source_commit': COMMIT,
                       'workloads': arms, 'results': results, 'postgres_image_id': IMAGE,
                       'app_images': {COMMIT: IMAGE}, 'renderer_images': {COMMIT: IMAGE},
                       'environment': 'controlled-linux-docker', 'cpu_count': 4, 'cpuset': '0-3',
                       'docker_engine_cpus': 4, 'docker_engine_memory_bytes': runner.FULL_MEMORY,
                       'preflight_blockers': [], 'postgres_image': evidence.POSTGRES, 'source_inputs': source,
                       'docker_architecture': 'amd64', 'runtime': {'app': inventory,
                           'renderer': {**inventory, 'node': 'v22.5.1',
                                        'npm_packages': {'node_modules/react': '19.1.1'}},
                           'postgres': {'image': IMAGE, 'os': 'linux', 'architecture': 'amd64',
                                        'version': 'postgres (PostgreSQL) 17.9 (Debian 17.9)'}}}
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            self.assertTrue(evidence.verify_bundle(root, COMMIT, source))
            lanes = {arm['lane']: root / f'run-{index}' for index, arm in enumerate(arms, 1)}
            for first, second in (('scale-1', 'scale-3'), ('endurance-60m-1', 'endurance-60m-2')):
                with self.subTest(replay=second):
                    target = lanes[second].with_suffix('.json')
                    original = target.read_bytes()
                    copied = evidence.read_json(lanes[first].with_suffix('.json'))
                    if first.startswith('endurance'):
                        # Replay only the hour inside a different standalone run.
                        changed = evidence.read_json(target)
                        changed['publication_endurance'] = copied['publication_endurance']
                        copied = changed
                    copied['note'] = 'reformatted'
                    runner.write_json(target, copied)
                    runner.hash_evidence(root)
                    rejected = not evidence.verify_bundle(root, COMMIT, source)
                    target.write_bytes(original)
                    runner.hash_evidence(root)
                    self.assertTrue(rejected)
            with self.subTest(copied_hour_log=True):
                log = lanes['endurance-60m-2'].with_suffix('.log')
                original = log.read_bytes()
                log.write_bytes(lanes['endurance-60m-1'].with_suffix('.log').read_bytes())
                runner.hash_evidence(root)
                rejected = not evidence.verify_bundle(root, COMMIT, source)
                log.write_bytes(original)
                runner.hash_evidence(root)
                self.assertTrue(rejected)
            with self.subTest(shared_log=True):
                log = lanes['endurance-60m-2'].with_suffix('.log')
                original = log.read_bytes()
                log.unlink()
                log.hardlink_to(lanes['endurance-60m-1'].with_suffix('.log'))
                rejected = not evidence.verify_bundle(root, COMMIT, source)
                log.unlink()
                log.write_bytes(original)
                self.assertTrue(rejected)
            self.assertTrue(evidence.verify_bundle(root, COMMIT, source))
            self.assertFalse(evidence.verify_bundle(root, 'c' * 40, source))
            self.assertFalse(evidence.verify_bundle(root, COMMIT, {**source, 'git_tree': 'e' * 40}))
            inventory['packages']['django'] = '5.2.18'
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            self.assertFalse(evidence.verify_bundle(root, COMMIT, source))
            inventory['packages']['django'] = '5.2.17'
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            report_file = root / 'run-1.json'
            report_file.write_text(report_file.read_text() + '\n')
            self.assertFalse(evidence.verify_bundle(root, COMMIT, source))
            runner.hash_evidence(root)
            self.assertTrue(evidence.verify_bundle(root, COMMIT, source))
            results[-1]['status'] = 'inconclusive'
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            self.assertFalse(evidence.verify_bundle(root, COMMIT, source))


    def test_https_requires_real_reuse_counters(self):
        arm = evidence.definition('private-https', COMMIT)
        report = fixture(arm)
        self.assertTrue(evidence.report_passed(report, arm, 0, transport()))
        altered = transport()
        altered['counts']['upstream_reused'] = 0
        self.assertFalse(evidence.report_passed(report, arm, 0, altered))


class PackageTests(unittest.TestCase):
    def test_exact_source_round_trip_preserves_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / 'repo'
            repo.mkdir()
            git = packager.git
            git('init', '-q', root=repo)
            source = repo / packager.PROVISIONING
            source.parent.mkdir()
            for revision in ('baseline', 'candidate'):
                source.write_text(revision + '\n')
                git('add', packager.PROVISIONING, root=repo)
                git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    'commit', '-qm', revision, root=repo)
                if revision == 'baseline':
                    baseline = git('rev-parse', 'HEAD', root=repo).decode().strip()
            candidate = git('rev-parse', 'HEAD', root=repo).decode().strip()
            (repo / '.env').write_text('synthetic untracked input\n')
            output = root / 'out'
            packager.package(repo, candidate, output, baseline)
            subprocess.run(['sha256sum', '--strict', '--check', 'SHA256SUMS'], cwd=output,
                           check=True, capture_output=True)
            clone = root / 'clone'
            git('clone', '-q', '--no-checkout', str(output / 'source.bundle'), str(clone), root=root)
            git('switch', '--detach', candidate, root=clone)
            self.assertFalse((clone / '.env').exists())
            self.assertEqual(git('show', f'{baseline}:{packager.PROVISIONING}', root=clone), b'baseline\n')
            self.assertEqual((clone / packager.PROVISIONING).read_text(), 'candidate\n')



class OrchestrationTests(unittest.TestCase):
    def run_with_engine(self, publication, interruption=False, collection_failure=None):
        arm = evidence.definition('backup-overlap' if publication else 'scale-1', COMMIT)
        events = []

        @contextmanager
        def service(_directory, _db, _image, _cpus, _renderer, _backup, _endpoint, observe):
            events.append('bridge ready')
            for index in range(4):
                observe(str(index))
            yield
            events.append('bridge ended')

        def command(args, **_kwargs):
            operation = args[1]
            events.append(operation)
            if operation == 'cp':
                Path(args[-1]).write_text(json.dumps(fixture(arm)))
            return SimpleNamespace(returncode=int(operation == collection_failure), stdout='app-id', stderr='')

        def stop_or_finish(*_args, **_kwargs):
            if interruption:
                raise KeyboardInterrupt
            return SimpleNamespace(stdout='0')

        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            result = {'replicate': 1, 'workload': arm, 'status': 'inconclusive'}
            with (patch.object(runner, 'publication_bridge', service), patch.object(runner, 'prepare_publication'),
                  patch.object(runner, 'capture_database', return_value='db-id'),
                  patch.object(runner, 'wait_for_database'), patch.object(runner, 'docker'),
                  patch.object(runner, 'snapshot', return_value={'app': snapshot(), 'db': snapshot(2)}),
                  patch.object(runner, 'container_snapshot', return_value=snapshot(2, 2)),
                  patch.object(runner, 'checked', stop_or_finish),
                  patch.object(runner.subprocess, 'run', command)):
                args = dict(token='unique', out=out, cpus='0-3', db_image=IMAGE, app_image=IMAGE,
                            renderer=IMAGE, endpoint='unix:///disposable')
                if interruption:
                    with self.assertRaises(KeyboardInterrupt):
                        runner.run_arm(arm, result, **args)
                else:
                    runner.run_arm(arm, result, **args)
            self.assertTrue((out / 'run-1.log').is_file())
            self.assertEqual(result['status'], 'inconclusive' if interruption or collection_failure else 'pass')
            if collection_failure:
                self.assertIn('Could not collect', result['error'])
            self.assertEqual(events[-2:], ['rm', 'rm'])
            if publication and not interruption:
                self.assertLess(events.index('bridge ready'), events.index('bridge ended'))

    def test_scale_arm(self):
        self.run_with_engine(False)

    def test_publication_arm(self):
        self.run_with_engine(True)

    def test_collection_failure_cleans_up_and_does_not_pass(self):
        for operation in ('logs', 'cp'):
            with self.subTest(operation=operation):
                self.run_with_engine(False, collection_failure=operation)

    def test_interruption_cleans_up_and_does_not_pass(self):
        self.run_with_engine(True, interruption=True)


class BridgeTests(unittest.TestCase):
    def test_database_tool_scope(self):
        database, _ = bridge.pg_command({'action': 'pg_dump', 'args': [*bridge.DUMP, '--snapshot=00000001-2']})
        self.assertEqual(database, 'muk_perf_ci')
        with self.assertRaises(ValueError):
            bridge.pg_command({'action': 'pg_restore', 'args': [*bridge.RESTORE, '--dbname=retained']})
        with self.assertRaises(ValueError):
            bridge.pg_command({'action': 'pg_dump', 'args': [*bridge.DUMP, '--file=/tmp/escape']})

    def test_renderer_rejects_external_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / 'outside'
            outside.mkdir()
            (outside / 'input.zip').touch()
            (outside / 'output').mkdir()
            scope = root / 'scope'
            scope.mkdir()
            (scope / 'link').symlink_to(outside)
            request = {'input': str(scope / 'link' / 'input.zip'), 'output': str(scope / 'link' / 'output')}
            with self.assertRaises(ValueError):
                bridge.renderer_paths(scope, request)

    def test_bridge_forwards_only_allowed_postgres_operation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            srv = bridge.Server(str(root / 'bridge.sock'), bridge.Handler)
            srv.backup, srv.database = True, 'fixture-db'
            seen = []

            def run(args, **options):
                seen.append(args)
                os.write(options['stdout'], b'dump fixture')
                return SimpleNamespace(returncode=0)

            thread = Thread(target=srv.serve_forever)
            thread.start()
            try:
                with (patch.dict(os.environ, {'PERF_BRIDGE_SOCKET': srv.server_address}),
                      patch.object(bridge.subprocess, 'run', run),
                      tempfile.TemporaryFile() as file):
                    with bridge.connect({'action': 'pg_dump', 'args': [*bridge.DUMP, '--snapshot=ABC-1']},
                                        (file.fileno(), file.fileno())) as conn:
                        self.assertEqual(conn.recv(bridge.PACKET), b'ok')
                    file.seek(0)
                    self.assertEqual(file.read(), b'dump fixture')
                    self.assertIn('fixture-db', seen[0])
            finally:
                srv.shutdown()
                thread.join()
                srv.server_close()


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL required for private TLS test')
class HttpsTests(unittest.TestCase):
    def test_tls_and_upstream_reuse_with_streamed_body(self):
        class Upstream(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def do_POST(self):
                self.server.protocols.append(self.headers['X-Forwarded-Proto'])
                body = self.rfile.read(int(self.headers['Content-Length'])) * 1000
                self.send_response_only(200)
                self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                self.wfile.write(f'{len(body):x}\r\n'.encode() + body + b'\r\n0\r\n\r\n')

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory() as temp, ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as server:
            root = Path(temp)
            runner.prepare_publication(root, True)
            server.protocols = []
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                output = root / 'transport.json'
                with https.proxy(server.server_port, root / 'tls.crt', root / 'tls.key', output) as port:
                    client = https.client_connection(port, root / 'tls.crt')
                    try:
                        for _ in range(2):
                            client.request('POST', '/', b'data', {'X-Forwarded-Proto': 'http'})
                            response = client.getresponse()
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.read(), b'data' * 1000)
                    finally:
                        client.close()
                self.assertEqual(server.protocols, ['https', 'https'])
                self.assertEqual(json.loads(output.read_text())['counts'],
                                 {'served': 2, 'downstream_reused': 1, 'upstream_reused': 1})
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main()
