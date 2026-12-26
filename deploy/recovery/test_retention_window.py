"""Synthetic object versions and a controllable clock. No provider credentials."""
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import json

import catalogue
import object_store


class RetentionWindowTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.stage = Path(scratch.name).resolve()
        self.output = self.stage / 'restored.age'
        self.remote = 'fixture:bucket/archive'
        self.now = catalogue.utc()
        self.expiry = self.now + timedelta(hours=1)
        self.locks = [self.expiry, self.expiry]
        self.advance = timedelta()
        backup_id = '20261201T120000Z-' + 'a' * 32
        payload = b'synthetic encrypted bytes'
        manifest = {'format': 1, 'backup_id': backup_id, 'ciphertext_bytes': len(payload),
                    'sha256': hashlib.sha256(payload).hexdigest()}
        self.objects = [payload, json.dumps(manifest).encode()]
        self.record = {
            'format': 1, 'backup_id': backup_id, 'state': 'verified',
            'capture_started_at': catalogue.stamp(), 'capture_completed_at': catalogue.stamp(),
            'verified_at': catalogue.stamp(), 'migrations_sha256': 'b' * 64,
            'binding': {'remote_sha256': hashlib.sha256(self.remote.encode()).hexdigest()},
            'ciphertext': manifest,
        }
        self.versions = ['archive-version', 'marker-version']
        self.proof = {'backup_id': backup_id, 'catalogue_sha256': catalogue.recovery_digest(self.record),
                      'archive_version': self.versions[0], 'marker_version': self.versions[1],
                      'mode': 'COMPLIANCE', 'retained_until': self.expiry.isoformat()}
        self.enterContext(patch.object(object_store, 'api', side_effect=self.provider))
        for module in (catalogue, object_store):
            self.enterContext(patch.object(module, 'utc', side_effect=lambda: self.now))

    def provider(self, operation, *args):
        key = args[args.index('--key') + 1]
        index = int(key.endswith('.json'))
        if '--version-id' not in args:
            self.assertEqual(operation, 'head-object')
            return {'VersionId': self.versions[index]}
        self.assertEqual(args[args.index('--version-id') + 1], self.versions[index])
        if operation == 'get-object-retention':
            return {'Retention': {'Mode': 'COMPLIANCE', 'RetainUntilDate': self.locks[index].isoformat()}}
        if operation == 'head-object':
            return {'ContentLength': len(self.objects[index])}
        self.assertEqual(operation, 'get-object')
        Path(args[-1]).write_bytes(self.objects[index])
        if index == 1:
            self.now += self.advance
        return {}

    def fetch(self):
        record = dict(self.record, state='retained', retention=self.proof)
        return object_store.compare(record, self.remote, self.stage,
                                    versions=self.versions, destination=self.output)

    def test_marker_requires_integer_format_and_byte_count(self):
        manifest = self.record['ciphertext']
        for field, value in [('format', True), ('format', 1.0),
                             ('ciphertext_bytes', float(len(self.objects[0])))]:
            self.objects[1] = json.dumps({**manifest, field: value}).encode()
            for action in ('prove', 'restore'):
                self.output = self.stage / f'{field}-{value}-{action}.age'
                with self.subTest(field=field, value=value, action=action):
                    with self.assertRaises(ValueError):
                        if action == 'prove':
                            object_store.compare(self.record, self.remote, self.stage)
                        else:
                            self.fetch()
                    self.assertEqual(list(self.stage.iterdir()), [])

    def test_marker_length_must_match_provider_metadata(self):
        for length in (True, float(len(self.objects[1])), len(self.objects[1]) - 1):
            self.output = self.stage / f'{length}.age'
            def inconsistent(operation, *args):
                result = self.provider(operation, *args)
                if operation == 'head-object' and self.versions[1] in args:
                    result['ContentLength'] = length
                return result

            with self.subTest(length=length), patch.object(object_store, 'api', side_effect=inconsistent):
                with self.assertRaises(ValueError):
                    self.fetch()
                self.assertEqual(list(self.stage.iterdir()), [])

    def test_null_version_cannot_promote_catalogue(self):
        path = self.stage / 'record.json'
        catalogue.durable(path, self.record)
        for key in ('marker_version', 'archive_version'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                catalogue.retain(path, dict(self.proof, **{key: 'null'}))
            self.assertEqual(catalogue.read(path), self.record)

    def test_shorter_lock_on_either_version_refuses_fetch(self):
        for i in range(2):
            self.locks = [self.expiry, self.expiry]
            self.locks[i] -= timedelta(seconds=1)
            with self.subTest(index=i), self.assertRaises(ValueError):
                self.fetch()
            self.assertFalse(self.output.exists())

    def test_proof_cannot_finish_at_expiry(self):
        self.advance = timedelta(hours=1)
        with self.assertRaises(ValueError):
            object_store.compare(self.record, self.remote, self.stage)
        self.assertEqual(list(self.stage.iterdir()), [])

    def test_extended_locks_do_not_extend_signed_deadline_during_fetch(self):
        self.locks = [self.expiry + timedelta(days=1)] * 2
        self.advance = timedelta(hours=1)
        with self.assertRaises(ValueError):
            self.fetch()
        self.assertEqual(list(self.stage.iterdir()), [])

    def test_valid_versions_can_be_recovered_before_deadline(self):
        self.locks[0] += timedelta(days=1)
        self.assertEqual(object_store.compare(self.record, self.remote, self.stage), self.proof)
        self.advance = timedelta(minutes=59, seconds=59)
        self.assertEqual(self.fetch(), self.proof)
        self.assertEqual(self.output.read_bytes(), self.objects[0])

    def test_fetch_refuses_unpinned_or_swapped_versions_before_network_access(self):
        record = dict(self.record, state='retained', retention=self.proof)
        for versions in (None, self.versions[::-1]):
            with self.subTest(versions=versions), self.assertRaises(ValueError):
                object_store.compare(record, self.remote, self.stage,
                                     versions=versions, destination=self.output)
        object_store.api.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_existing_catalogue_with_null_version_is_not_selectable(self):
        proof = dict(self.proof, marker_version='null')
        with self.assertRaises(ValueError):
            catalogue.chosen(dict(self.record, state='retained', retention=proof))
