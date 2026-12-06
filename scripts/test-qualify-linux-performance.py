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
COMMIT = 'a' * 40
IMAGE = 'sha256:' + 'b' * 64


def snapshot(memory=4, cpu_count=4):
    return {'cpu.max': f'{cpu_count * 100000} 100000', 'cpuset.cpus.effective': '0-3',
            'memory.max': str(memory * runner.GIB), 'memory.swap.max': '0', 'memory.events': 'oom_kill 0'}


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
    endurance.update(requested_duration_seconds=duration, duration_seconds=duration, interval_seconds=5,
                     waves_completed=waves, waves=waves, write_count=writes, download_count=downloads,
                     diagnostics={'request_p95': {'report': dict.fromkeys(
                         ('wall-ms', 'worker-queue-ms', 'sql-ms', 'directory-lock-acquire-ms', 'directory-lock-hold-ms'), 5)}})
    if duration > 120:
        count = 119 if duration == 3600 else 29
        endurance['maximum_transfer'] = {**measure(count), 'verified_bytes': count * 64 * 1024**2}
    if arm['backup_overlap']:
        endurance.update(backup_captures=[{'interrupted': False}, {'interrupted': True}],
                         backup_restores=[{'rejected': False, 'restored_versions': 3},
                                          {'rejected': True, 'restored_versions': 0}],
                         backup_overlap=dict.fromkeys(('capture', 'restore', 'ordinary'), {'report': {}}))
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
        data = dict.fromkeys(runner.CGROUP_FILES, '') | expected
        with patch.object(runner, 'docker', side_effect=lambda *_args: ''.join(
                f'@@{key}\n{value}\n' for key, value in data.items())):
            self.assertEqual(runner.container_snapshot('app', '0,1,2,3', 4 * runner.GIB), data)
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
                runner.write_json(root / f'run-{index}.json', fixture(arm))
                (root / f'run-{index}.log').write_text('unit test fixture\n')
                results.append({'workload': arm, 'replicate': index, 'status': 'pass', 'exit_code': 0,
                                'oom_killed': False, 'before': {'app': snapshot(), 'db': snapshot(2)},
                                'after': {'app': snapshot(), 'db': snapshot(2)},
                                'renderer_snapshots': [snapshot(2, 2)] * 4 if arm['duration_seconds'] else []})
                if arm['private_https']:
                    runner.write_json(root / f'run-{index}-https.json', transport())
            summary = {'schema': 1, 'mode': 'suite', 'status': 'pass', 'source_commit': COMMIT,
                       'workloads': arms, 'results': results, 'postgres_image_id': IMAGE,
                       'app_images': {COMMIT: IMAGE}, 'renderer_images': {COMMIT: IMAGE},
                       'environment': 'controlled-linux-docker', 'cpu_count': 4, 'cpuset': '0-3',
                       'docker_engine_cpus': 4, 'docker_engine_memory_bytes': runner.FULL_MEMORY,
                       'preflight_blockers': []}
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            self.assertTrue(evidence.verify_bundle(root, COMMIT))
            self.assertFalse(evidence.verify_bundle(root, 'c' * 40))
            report_file = root / 'run-1.json'
            report_file.write_text(report_file.read_text() + '\n')
            self.assertFalse(evidence.verify_bundle(root, COMMIT))
            runner.hash_evidence(root)
            self.assertTrue(evidence.verify_bundle(root, COMMIT))
            results[-1]['status'] = 'inconclusive'
            runner.write_json(root / 'summary.json', summary)
            runner.hash_evidence(root)
            self.assertFalse(evidence.verify_bundle(root, COMMIT))

    def test_https_requires_real_reuse_counters(self):
        arm = evidence.definition('private-https', COMMIT)
        report = fixture(arm)
        self.assertTrue(evidence.report_passed(report, arm, 0, transport()))
        altered = transport()
        altered['counts']['upstream_reused'] = 0
        self.assertFalse(evidence.report_passed(report, arm, 0, altered))


class OrchestrationTests(unittest.TestCase):
    def run_with_engine(self, publication, interruption=False):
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
            return SimpleNamespace(returncode=0, stdout='app-id', stderr='')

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
            self.assertEqual(result['status'], 'inconclusive' if interruption else 'pass')
            self.assertEqual(events[-2:], ['rm', 'rm'])
            if publication and not interruption:
                self.assertLess(events.index('bridge ready'), events.index('bridge ended'))

    def test_scale_arm(self):
        self.run_with_engine(False)

    def test_publication_arm(self):
        self.run_with_engine(True)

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
