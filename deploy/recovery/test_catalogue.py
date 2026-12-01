from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import os

import catalogue
import object_store


class CatalogueTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.staging = self.root / 'staging'
        self.staging.mkdir(mode=0o700)
        self.bound = {'profile': 'admin', 'kind': 'postgres'}

    def test_interrupted_transport_resumes_bound_ciphertext(self):
        def encrypt(_, __, output):
            output.write_bytes(b'private synthetic ciphertext')

        def publish(prefix, backup_id, encrypted, _, *, uploaded):
            uploaded()
            return catalogue.transport.manifest_for(backup_id, encrypted)

        with patch.dict(os.environ, {'MUK_BACKUP_REMOTE':'fixture:backup', 'PGDATABASE':'fixture', 'MUK_BACKUP_RECIPIENT':'test'}), \
                patch.object(catalogue, 'migrations', return_value='b'*64), \
                patch.object(catalogue.transport, 'encrypt_dump', side_effect=encrypt), \
                patch.object(catalogue.transport, 'publish_encrypted', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                catalogue.capture(self.root, self.staging, self.bound)
        record, = self.root.glob('*.json')
        original = catalogue.read(record)
        with self.assertRaises(ValueError):
            catalogue.chosen(original, retained=False)
        with self.assertRaises(ValueError):
            catalogue.resume(record, self.staging, {'profile':'preview'})
        with patch.dict(os.environ, {'MUK_BACKUP_REMOTE':'fixture:backup'}), \
                patch.object(catalogue.transport,'publish_encrypted',side_effect=publish):
            final = catalogue.resume(record, self.staging, self.bound)
        self.assertEqual(final['ciphertext'], original['ciphertext'])
        self.assertEqual((final['state'], final['attempts']), ('verified', 2))

    def test_conflicting_retention_proof_and_expiry(self):
        backup_id = '20261201T120000Z-'+'a'*32
        item = {'format': 1, 'backup_id':backup_id, 'binding':self.bound,
                'capture_started_at':catalogue.stamp(), 'capture_completed_at':catalogue.stamp(),
                'migrations_sha256':'b'*64, 'ciphertext':{'sha256':'c'*64},
                'verified_at':catalogue.stamp(), 'state':'verified'}
        path = self.root / 'record.json'
        catalogue.durable(path, item)
        proof = {'backup_id': backup_id, 'catalogue_sha256':'d'*64, 'archive_version':'1', 'marker_version':'2',
                 'retained_until':(catalogue.utc()+timedelta(days=1)).isoformat(), 'mode':'COMPLIANCE'}
        with self.assertRaises(ValueError):
            catalogue.retain(path, proof)
        proof['catalogue_sha256'] = catalogue.recovery_digest(item)
        retained = catalogue.retain(path, proof)
        catalogue.chosen(retained)
        self.assertEqual(catalogue.recovery_digest(retained), proof['catalogue_sha256'])
        with patch.object(catalogue, 'utc', return_value=catalogue.utc()+timedelta(days=2)):
            with self.assertRaises(ValueError):
                catalogue.chosen(retained)

    def test_remote_binding_rejected_before_network_access(self):
        record={'binding':{'remote_sha256':hashlib.sha256(b'vault:archive/expected').hexdigest()}}
        with patch.object(object_store, 'api') as remote, self.assertRaises(ValueError):
            object_store.compare(record, 'vault:archive/wrong', self.staging)
        remote.assert_not_called()

    def test_incompatible_backup_path_and_concurrent_catalogue_lock(self):
        with catalogue.locked(self.root):
            with self.assertRaises(BlockingIOError):
                with catalogue.locked(self.root):
                    pass
