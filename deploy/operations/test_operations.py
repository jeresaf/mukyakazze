from datetime import UTC, datetime
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agent import backup, exposition, log_metrics, magazine, snapshot
from receiver import entries, heartbeat, store


class OperationsTests(unittest.TestCase):
    def test_path_and_identity_do_not_enter_metric_names(self):
        event = {'muk': 'request', 'at': 99, 'request_id': 'a'*32, 'operation': 'secret@example.test',
                 'status': 200, 'total_ms': 12.5, 'worker_queue_ms': 3, 'cookie': 'synthetic-secret'}
        result = log_metrics('backend', BytesIO(json.dumps(event).encode()), 100)
        self.assertEqual(result['backend_other_2xx_requests'], 1)
        self.assertEqual(result['backend_other_queue_p95'], 3)
        self.assertNotIn('secret', json.dumps(result))
        self.assertNotIn('a'*32, json.dumps(result))

    def test_expired_samples_are_not_served(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            snapshot(root, 'https', {'https_live': 1, 'backend_untrusted': 88}, 1000)
            self.assertIn(b'muk_https_live 1', exposition(root, 1000))
            self.assertNotIn(b'backend_untrusted', exposition(root, 1000))
            self.assertIn(b'muk_https_sample_up 0', exposition(root, 1151))
            self.assertNotIn(b'muk_https_live', exposition(root, 1151))

    def test_custody_degradation_and_backup_failure(self):
        self.assertEqual(magazine({'status': 'degraded', 'mode': 'preview',
                                   'problems': ['custody_unavailable']})['magazine_integrity_fault'], 1)
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.assertEqual(backup(root/'missing', root/'unrestored'),
                             {'backup_backup_valid': 0, 'backup_restore_valid': 0})

    def test_receivers_are_bounded_and_heartbeat_expires(self):
        event = {'alerts': [{'labels': {'alertname': 'stale_attempt', 'severity': 'critical',
                                       'other': 'must not persist'}, 'status': 'firing'}]}
        self.assertNotIn('other', entries('/escalation', event)[0])
        with self.assertRaises(ValueError):
            entries('/operations', event)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            now = int(datetime.now(UTC).timestamp())
            store(root, [{'severity': 'heartbeat', 'received_at': now-120}])
            self.assertTrue(heartbeat(root/'heartbeat', 180))
            self.assertFalse(heartbeat(root/'heartbeat', 60))
