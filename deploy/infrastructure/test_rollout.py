"""Exercise release admission and safety stops without a live Docker endpoint."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import artifacts
import rollout


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.release = {'images': {role: {'manifest': 'sha256:' + str(index+1)*64,
                                         'config': 'sha256:' + str(index+5)*64}
                                    for index, role in enumerate(('backend', 'admin'))}}

    def config(self, preview):
        services = {}
        for role in ('backend', 'migrate', 'admin'):
            image = self.release['images']['admin' if role == 'admin' else 'backend']
            mounts = rollout.SOCKET_TARGETS[role].copy()
            if role == 'backend' and not preview:
                mounts.remove('/run/muk-render-artifacts')
            services[role] = {
                'image': 'registry.example.test/muk/' + role + '@' + image['manifest'],
                'pull_policy': 'never', 'read_only': True,
                'volumes': [{'type': 'bind', 'target': target, 'source': str(self.root),
                             'read_only': target != '/run/muk-verification'} for target in mounts],
                'environment': {
                    'DJANGO_SETTINGS_MODULE': 'config.production', 'DJANGO_DEBUG': '0',
                    'MUK_MFA_MODE': 'enforced', 'MUK_MFA_KEYS': 'fixture',
                    'MUK_MAGAZINE_COMPONENT': 'web', 'TRUSTED_LOGIN_PROXY_CIDRS': '172.29.73.2/32',
                    'TRUST_HTTPS_PROXY': '1', 'TMPDIR': '/run/muk-verification',
                    'MUK_MAGAZINE_OPERATIONS': 'preview' if preview and role == 'backend' else 'disabled',
                    'POSTGRES_DB': 'fixture', 'POSTGRES_HOST': 'db.example.test', 'POSTGRES_USER': role,
                    'MUK_ADMIN_HOST': 'admin.example.test',
                },
            }
        services['admin']['ports'] = [{'host_ip': '127.0.0.1', 'target': port, 'protocol': 'tcp'} for port in (80, 443)]
        return {'services': services, 'networks': {'proxy': {'internal': True}}}

    def inspect(self, ref):
        key = 'admin' if ref.split('@')[0].endswith('/admin') else 'backend'
        return {'Id': self.release['images'][key]['config'], 'RepoDigests': [ref]}

    def accept(self, config, profile):
        return rollout.configuration(config, self.release, profile, self.root, self.inspect)

    def test_both_profile_mount_policies(self):
        for profile in ('admin', 'preview'):
            self.assertEqual(self.accept(self.config(profile == 'preview'), profile), 'admin.example.test')

    def test_mfa_and_untrusted_image_rejected(self):
        config = self.config(False)
        config['services']['backend']['environment']['MUK_MFA_MODE'] = 'off'
        with self.assertRaises(ValueError):
            self.accept(config, 'admin')
        config = self.config(False)
        config['services']['backend']['image'] = 'registry.example.test/muk/backend@sha256:' + 'a'*64
        with self.assertRaises(ValueError):
            self.accept(config, 'admin')

    def test_socket_and_writable_custody_rejected(self):
        config = self.config(True)
        mounts = config['services']['backend']['volumes']
        next(row for row in mounts if row['target'] == '/run/muk-render-artifacts')['read_only'] = False
        with self.assertRaises(ValueError):
            self.accept(config, 'preview')
        config = self.config(False)
        config['services']['backend']['volumes'].append(
            {'type': 'bind', 'target': '/var/run/docker.sock', 'source': '/var/run/docker.sock'})
        with self.assertRaises(ValueError):
            self.accept(config, 'admin')

    def test_edge_wildcard_binding_is_rejected(self):
        config = self.config(False)
        config['services']['admin']['ports'][0]['host_ip'] = '0.0.0.0'
        with self.assertRaises(ValueError):
            self.accept(config, 'admin')

    def test_security_review_requires_exact_current_findings(self):
        critical = ['CVE-fixture', 'library', '1.0', 'CRITICAL']
        manifest = {'source_commit': 'fixture', 'images': {'backend': {'findings': [critical]}}}
        now = datetime.fromisoformat('2026-11-30T12:00:00+00:00')
        record = {'source_commit': 'fixture', 'exceptions': []}
        with self.assertRaises(ValueError):
            artifacts.security_review(record, manifest, now=now)
        item = {'image': 'backend', 'finding': critical, 'reason': 'Synthetic review',
                'expires_at': '2026-12-01T00:00:00Z'}
        record['exceptions'].append(item)
        artifacts.security_review(record, manifest, now=now)
        item['expires_at'] = '2026-11-30T11:00:00Z'
        with self.assertRaises(ValueError):
            artifacts.security_review(record, manifest, now=now)

    def test_failed_start_holds_checkpoint_and_compatible_rollback_does_not_migrate(self):
        self.root.chmod(0o700)
        args = SimpleNamespace(state=self.root, target='fixture', profile='admin', commit='2'*40,
                               action='freeze', https_port=443, https_ca=None)
        with patch.object(rollout, 'authorization', return_value={'operation': 'upgrade'}) as auth, \
                patch.object(rollout, 'backup') as backup, patch.object(rollout, 'execute') as run, \
                patch.object(rollout, 'probe') as probe, redirect_stdout(StringIO()):
            rollout.operations(args, ['fixture'], 'admin.example.test', 'fixture')
            marker = self.root / 'maintenance.json'
            original = json.loads(marker.read_bytes())
            args.action = 'migrate'
            rollout.operations(args, ['fixture'], 'admin.example.test', 'fixture')
            self.assertEqual(json.loads(marker.read_bytes())['migrated_for'], args.commit)
            self.assertEqual(backup.call_args.args[1]['freeze_id'], original['freeze_id'])
            args.action = 'start'
            probe.side_effect = OSError('synthetic certificate failure')
            with self.assertRaises(OSError):
                rollout.operations(args, ['fixture'], 'admin.example.test', 'fixture')
            self.assertIn('stop', run.call_args.args[0])
            self.assertTrue(marker.exists())

            run.reset_mock()
            auth.return_value = {'operation': 'rollback'}
            args.commit = '1'*40
            probe.side_effect = None
            rollout.operations(args, ['fixture'], 'admin.example.test', 'fixture')
            self.assertFalse(marker.exists())
            self.assertEqual(json.loads((self.root/'last-completed.json').read_bytes())['source_commit'], args.commit)
            self.assertFalse(any(call.args[0][-1] == 'migrate' for call in run.call_args_list))


if __name__ == '__main__':
    unittest.main()
