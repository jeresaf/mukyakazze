import io
import json
import os
import unittest
from unittest.mock import patch

from performance_executor import executor_evidence
from performance_topology import LAYOUTS, PRIMARY_PORT, TRANSFER_PORT, configured_layout, fixture_port


class ExecutorEvidenceTests(unittest.TestCase):
    def test_detects_local_saturation_with_idle_peer_and_transfer(self):
        tick = 1_000_000
        lifecycle = [
            dict(muk='fixture_executor_worker', tick=0, action='online', worker=139, threads=1, pool='shared'),
            dict(muk='fixture_executor_worker', tick=0, action='online', worker=142, threads=1, pool='shared'),
            dict(muk='fixture_executor_worker', tick=0, action='online', worker=178, threads=1, pool='transfer'),
        ]
        jobs = [
            dict(muk='fixture_executor', worker=139, queued=0, admitted=0, finished=8*tick,
                 route='publication_download', redispatched=False, reused=False, post_http_unparsed=False),
            dict(muk='fixture_executor', worker=139, queued=2*tick, admitted=8*tick, finished=9*tick,
                 route='listing', redispatched=True, reused=True, post_http_unparsed=False),
            dict(muk='fixture_executor', worker=142, queued=0, admitted=0, finished=5*tick,
                 route='report', redispatched=True, reused=False, post_http_unparsed=False),
            dict(muk='fixture_executor', worker=142, queued=10*tick, admitted=10*tick, finished=11*tick,
                 route='unparsed', redispatched=True, reused=False, post_http_unparsed=True),
        ]
        log = io.BytesIO(b'\n'.join(json.dumps(row, separators=(',', ':')).encode() for row in lifecycle + jobs[::-1]))
        report = executor_evidence(log)
        listing = report['pools']['shared']['listing']
        self.assertEqual(listing['queue_p95_ms'], 6)
        self.assertEqual(listing['total_wait_with_idle_peer_ms'], 3)
        self.assertEqual(listing['total_wait_with_local_transfer_ms'], 6)
        self.assertEqual(listing['with_idle_peer_while_local_full'], 1)
        self.assertEqual(report['workers'][0]['http_reused_dispatches'], 1)
        self.assertEqual(report['workers'][1]['http_reused_dispatches'], 0)
        self.assertEqual(report['workers'][1]['socket_redispatches'], 2)
        self.assertEqual(report['workers'][1]['post_http_unparsed_dispatches'], 1)
        self.assertTrue(all('worker' not in worker for worker in report['workers']))

    def test_idle_worker_across_pools_is_not_counted_as_a_peer(self):
        rows = [
            {'muk': 'fixture_executor_worker', 'worker': number, 'tick': 0, 'action': 'online', 'pool': pool, 'threads': 1}
            for number, pool in ((1, 'admin'), (2, 'transfer'))
        ]
        rows.extend([
            dict(muk='fixture_executor', worker=1, queued=0, admitted=0, finished=9_000_000,
                 route='report', redispatched=False, reused=False, post_http_unparsed=False),
            dict(muk='fixture_executor', worker=1, queued=3_000_000, admitted=9_000_000, finished=10_000_000,
                 route='listing', redispatched=False, reused=False, post_http_unparsed=False),
        ])
        report = executor_evidence(io.BytesIO(b'\n'.join(json.dumps(row, separators=(',', ':')).encode() for row in rows)))
        self.assertEqual(report['pools']['admin']['listing']['with_idle_peer_while_local_full'], 0)


class ExploratoryLayoutTests(unittest.TestCase):
    def test_only_exact_synthetic_receipt_downloads_select_transfer_port(self):
        root = '/api/v1/magazine-receipts/69e95220-ee47-4b33-87cb-be438b472999/'
        target = root + 'artifacts/magazine.pdf/'
        self.assertEqual(fixture_port(LAYOUTS['split4'], 'GET', target), TRANSFER_PORT)
        for method, path in (('GET', root), ('POST', target), ('GET', target + 'extra'),
                             ('GET', '/api/v1/admin/issues/artifacts/magazine.pdf/')):
            self.assertEqual(fixture_port(LAYOUTS['split4'], method, path), PRIMARY_PORT)
        self.assertEqual(fixture_port(LAYOUTS['control'], 'GET', target), PRIMARY_PORT)
        self.assertEqual(fixture_port(None, 'GET', target), PRIMARY_PORT)

    def test_every_alternative_uses_the_same_database_thread_budget(self):
        for layout in LAYOUTS.values():
            self.assertEqual(sum(pool.workers * pool.threads for pool in layout), 16)
            self.assertLessEqual(sum(pool.workers * pool.connections for pool in layout), 4000)

    def test_real_runtime_and_acceptance_cannot_enable_experimental_layout(self):
        with patch.dict(os.environ, {'PERF_R2_LAYOUT': 'split4'}, clear=True):
            with self.assertRaisesRegex(AssertionError, 'disposable CI database'):
                configured_layout()
        allowed = {'PERF_R2_LAYOUT': 'split4', 'PERF_DISPOSABLE_DATABASE': 'muk_perf_ci', 'POSTGRES_DB': 'muk_perf_ci',
                   'POSTGRES_HOST': '127.0.0.1', 'DJANGO_DEBUG': '1', 'GITHUB_ACTIONS': 'true'}
        with patch.dict(os.environ, allowed, clear=True):
            with self.assertRaisesRegex(AssertionError, 'dedicated exploratory qualification'):
                configured_layout()
