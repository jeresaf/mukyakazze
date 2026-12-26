import importlib.util
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('backup', Path(__file__).with_name('backup-encrypted.py'))
backup = importlib.util.module_from_spec(spec); spec.loader.exec_module(backup)


class BackupTests(unittest.TestCase):
    def test_remote_validation(self):
        self.assertEqual(backup.remote_prefix('vault:backups/muk/'), 'vault:backups/muk')
        for name in ('', ':local:/tmp', 'vault:../else', '-vault:prefix', 'vault:'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                backup.remote_prefix(name)

    def test_manifest_detects_corruption_and_wrong_identity(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'cipher'; path.write_bytes(b'ciphertext')
            manifest = backup.manifest_for('id', path)
            backup.verify_manifest('id', manifest, path)
            with self.assertRaises(ValueError): backup.verify_manifest('wrong', manifest, path)
            path.write_bytes(b'ciphertexU')
            with self.assertRaises(ValueError): backup.verify_manifest('id', manifest, path)

    def test_conflicting_manifest_rejected_before_ciphertext_download(self):
        backup_id = '20261130T120000Z-'+'a'*32
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)/'source'
            source.write_bytes(b'ciphertext')
            destination = Path(d)/'restore'
            manifest = json.dumps(backup.manifest_for(backup_id, source))
            ambiguous = r'{"ciphertext_\u0062ytes": 1, ' + manifest[1:]

            def transfer(remote, local):
                if remote.endswith('.json'):
                    local.write_text(ambiguous, encoding='utf-8')
                else:
                    local.write_bytes(source.read_bytes())

            with patch.object(backup, 'transfer', side_effect=transfer) as fetch:
                with self.assertRaisesRegex(ValueError, 'Duplicate'):
                    backup.fetch_backup('vault:prefix', backup_id, destination)
                self.assertEqual(fetch.call_count, 1)
                self.assertFalse(destination.exists())

    def test_conflicting_custody_receipt_cannot_mark_backup_fresh(self):
        now = datetime(2026, 11, 30, 12, 30, tzinfo=timezone.utc)
        manifest = dict(format=1, backup_id='20261130T120000Z-'+'a'*32, sha256='b'*64, ciphertext_bytes=123)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'receipt'
            backup.write_custody_receipt(path, manifest, now)
            receipt = path.read_text(encoding='utf-8')
            path.write_text('{"kind":"unverified",' + receipt[1:], encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                backup.check_custody_receipt(path, 45, now)

    def test_failed_encryption_never_uploads(self):
        with patch.object(backup, 'encrypt_dump', side_effect=RuntimeError('failure')), patch.object(backup, 'transfer') as transfer:
            with self.assertRaises(RuntimeError): backup.create_backup('vault:prefix', 'muk', 'age1'+'a'*58)
            transfer.assert_not_called()

    def test_no_overwrite_on_fetch(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'existing'; path.write_bytes(b'keep')
            with self.assertRaises(ValueError): backup.fetch_backup('vault:prefix', '20261129T000000Z-'+'a'*32, path)
            self.assertEqual(path.read_bytes(), b'keep')

    def test_custody_receipt_requires_fresh_coordinated_backup(self):
        now = datetime(2026, 11, 30, 12, 30, tzinfo=timezone.utc)
        manifest = dict(format=1, backup_id='20261130T120000Z-'+'a'*32, sha256='b'*64, ciphertext_bytes=123)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'custody.json'
            with self.assertRaises(ValueError):
                backup.check_custody_receipt(path, 45, now)
            backup.write_custody_receipt(path, manifest, now)
            self.assertEqual(backup.check_custody_receipt(path, 30, now), {'status':'fresh', 'age_seconds':1800})
            with self.assertRaises(ValueError):
                backup.check_custody_receipt(path, 30, now + timedelta(seconds=1))
            with self.assertRaises(ValueError):
                backup.check_custody_receipt(path, 90, now - timedelta(seconds=1))
            path.write_text(json.dumps(manifest), encoding='utf-8')
            with self.assertRaises(ValueError):
                backup.check_custody_receipt(path, 90, now)


if __name__ == '__main__':
    unittest.main()
