"""Exercise the retention verifier on disposable, locally signed records."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import catalogue


class SignedProofTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        private = root / 'test.key'
        self.public = root / 'test.pub'
        self.proof = root / 'proof.json'
        self.raw = b'{ "backup_id": "synthetic" }\n'
        self.proof.write_bytes(self.raw)
        self.enterContext(patch.dict(os.environ, GITHUB_ACTIONS='true', PGDATABASE='muk_07d_fixture'))
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', private], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(['openssl', 'pkey', '-in', private, '-pubout', '-out', self.public], check=True)
        subprocess.run(['openssl', 'dgst', '-sha256', '-sign', private,
                        '-out', root / 'proof.json.sig', self.proof], check=True)
        for path in root.iterdir():
            path.chmod(0o600)

    def test_parse_the_exact_bytes_delivered_to_openssl(self):
        with (patch.object(catalogue.transport, 'run', wraps=catalogue.transport.run) as verify,
              patch.object(catalogue.json, 'loads', wraps=catalogue.json.loads) as decode):
            self.assertEqual(catalogue.signed_proof(self.proof, self.public), {'backup_id': 'synthetic'})
        verify.assert_called_once()
        decode.assert_called_once()
        self.assertIs(decode.call_args.args[0], verify.call_args.kwargs['input'])
        self.assertEqual(verify.call_args.kwargs.get('input'), self.raw)
        self.assertNotIn(str(self.proof), verify.call_args.args[0])

    def test_unsigned_whitespace_change_rejected_before_json_decoding(self):
        self.proof.write_bytes(self.raw.rstrip())
        with patch.object(catalogue.json, 'loads') as decode, self.assertRaises(RuntimeError):
            catalogue.signed_proof(self.proof, self.public)
        decode.assert_not_called()

    def test_oversized_proof_rejected_before_verification(self):
        self.proof.write_bytes(self.raw.ljust(catalogue.MAX_RECORD + 1))
        with patch.object(catalogue.transport, 'run') as verify, self.assertRaises(ValueError):
            catalogue.signed_proof(self.proof, self.public)
        verify.assert_not_called()

    def test_fixture_key_rejected_outside_disposable_database(self):
        with patch.dict(os.environ, PGDATABASE='unrelated_fixture'), self.assertRaises(ValueError):
            catalogue.signed_proof(self.proof, self.public)
