import importlib.util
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

    def test_failed_encryption_never_uploads(self):
        with patch.object(backup, 'encrypt_dump', side_effect=RuntimeError('failure')), patch.object(backup, 'transfer') as transfer:
            with self.assertRaises(RuntimeError): backup.create_backup('vault:prefix', 'muk', 'age1'+'a'*58)
            transfer.assert_not_called()

    def test_no_overwrite_on_fetch(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'existing'; path.write_bytes(b'keep')
            with self.assertRaises(ValueError): backup.fetch_backup('vault:prefix', '20261129T000000Z-'+'a'*32, path)
            self.assertEqual(path.read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
