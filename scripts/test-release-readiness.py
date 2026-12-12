"""Synthetic evidence only. No deployment, Docker, network or real database."""
import importlib.util
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
import magazine_release as magazine

spec = importlib.util.spec_from_file_location('release', Path(__file__).with_name('release-readiness.py'))
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
COMMIT = 'a'*40
TARGET = 'synthetic-test'


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


def measurements(n, mixed=False):
    keys = ['statistics','listing','search','date_filter','report','create'] + (['verify'] if mixed else [])
    return {k: {'requests': 50 if k in ('create','verify') else n,
                'statuses': {'201' if k == 'create' else '200': 50 if k in ('create','verify') else n},
                'p95_ms': 200, 'budget_met': True,
                'budget_p95_ms': 1000 if k in ('create','verify') else 500} for k in keys}


class EvidenceFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        perf = self.root/'performance'; perf.mkdir()
        write(perf/'summary.json', dict(source_commit=COMMIT, environment='controlled-local-docker',
              profile='scale', server='4x4', gin_fastupdate='off', repetitions=3, app_cpus=4, db_cpus=2,
              app_memory='4g', db_memory='2g', db_shm='256m', docker_engine_cpus=8,
              docker_engine_memory_bytes=16*1024**3, app_image_id='sha256:'+'1'*64,
              postgres_image_id='sha256:'+'2'*64, qualified=True,
              results=[dict(replicate=i,passed=True,exit_code=0,oom_killed=False) for i in range(1,4)]))
        report = dict(source_commit=COMMIT, profile='scale', seed_occurrences=50000, concurrent_sessions=50,
                      server=dict(configuration='4x4', workers=4, threads_per_worker=4),
                      correctness_passed=True, latency_targets_met=True, measurements=measurements(100),
                      gin_index=dict(mode='off'), mixed=dict(correctness_passed=True, latency_targets_met=True,
                      waves_completed=7, expected_requests=350, measurements=measurements(50, True),
                      reconciliation={**{k:50 for k in ('created','creation_audits','distinct_creation_titles',
                      'verified','verification_history','verification_audits')}, 'final_occurrences':50652}))
        for i in range(1,4): write(perf/f'run-{i}.json', report)
        self.manifest = dict(format=1, source_commit=COMMIT, target=TARGET, gates={})
        for gate in release.GATES:
            path = 'performance/index.json' if gate == 'controlled_performance' else gate+'.txt'
            if gate != 'controlled_performance': (self.root/path).write_text('Synthetic reviewer fixture only')
            self.manifest['gates'][gate] = dict(status='PASS', reviewer='Synthetic reviewer', evidence=path, sha256='')
        self.refresh()

    def refresh(self):
        perf = self.root/'performance'
        write(perf/'index.json', {p.name: release.digest_file(p) for p in perf.glob('*.json') if p.name!='index.json'})
        for entry in self.manifest['gates'].values():
            entry['sha256'] = release.digest_file(self.root/entry['evidence'])
        write(self.root/'release.json', self.manifest)

    def verify(self):
        return release.verify_bundle(self.root, COMMIT, TARGET, release.load_performance_evaluator(), profile='admin')


class GateTests(EvidenceFixture):
    def test_complete_bundle_is_review_only(self):
        self.assertEqual(self.verify()['status'], 'READY_FOR_OWNER_REVIEW')
        self.assertIs(self.verify()['deployment_authorized'], False)

    def test_raw_performance_report_cannot_double_as_gate_review(self):
        self.manifest['gates']['functional_ci']['evidence'] = 'performance/run-1.json'
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.verify()

    def test_hardlinked_repetitions_rejected(self):
        second = self.root/'performance/run-2.json'
        second.unlink()
        second.hardlink_to(self.root/'performance/run-1.json')
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.verify()

    def test_missing_gate(self):
        del self.manifest['gates']['privileged_mfa_and_account_recovery']; self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_pending_gate(self):
        self.manifest['gates']['functional_ci']['status']='PENDING'; self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_commit(self):
        self.manifest['source_commit']='b'*40; self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_target(self):
        self.manifest['target']='other'; self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_modified_review_evidence(self):
        (self.root/'functional_ci.txt').write_text('changed')
        with self.assertRaises(ValueError): self.verify()

    def test_modified_raw_report(self):
        (self.root/'performance/run-1.json').write_text('{}')
        with self.assertRaises(ValueError): self.verify()

    def change_report(self, change):
        path=self.root/'performance/run-2.json'; report=release.read_json(path); change(report); write(path, report); self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_latency_failure_even_with_passing_flags(self):
        self.change_report(lambda r:r['mixed']['measurements']['search'].update(p95_ms=500))

    def test_reconciliation_failure(self):
        self.change_report(lambda r:r['mixed']['reconciliation'].update(verified=49))

    def test_gin_mode_mismatch(self):
        self.change_report(lambda r:r['gin_index'].update(mode='on'))

    def test_path_traversal(self):
        self.manifest['gates']['functional_ci']['evidence']='../escape.txt'
        write(self.root/'release.json',self.manifest)
        with self.assertRaises(ValueError): self.verify()

    def test_duplicate_json_field(self):
        (self.root/'release.json').write_text('{"format":1,"format":1}')
        with self.assertRaises(ValueError): self.verify()

    def test_underpowered_host(self):
        path=self.root/'performance/summary.json'; summary=release.read_json(path); summary['docker_engine_cpus']=2
        write(path,summary); self.refresh()
        with self.assertRaises(ValueError): self.verify()

    def test_missing_repetition(self):
        path=self.root/'performance/summary.json'; summary=release.read_json(path); summary['results'].pop()
        write(path,summary); self.refresh()
        with self.assertRaises(ValueError): self.verify()


class MagazineGateTests(EvidenceFixture):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        self.date = '2026-11-29T10:00:00Z'
        self.reviews = {}
        self.manifest['format'] = 2
        for name in release.MAGAZINE_GATES:
            self.reviews[name] = dict(format=1, source_commit=COMMIT, target=TARGET,
                scope={'magazine_qualification': 'synthetic', 'magazine_governance': 'governance'}.get(name, 'target-equivalent'),
                reviewed_at=self.date, details={}, attachments={})
            self.manifest['gates'][name] = dict(status='PASS', reviewer='fixture-reviewer', evidence=name+'.json', sha256='')
        self.fill_reviews()
        self.save()

    def add_attachment(self, gate, name, body=None):
        path = self.root / (gate + '-' + name + ('.json' if body is not None else '.txt'))
        if body is None:
            path.write_text('Synthetic evidence for policy tests', encoding='utf-8')
        else:
            write(path, body)
        self.reviews['magazine_' + gate]['attachments'][name] = {'path': path.name, 'sha256': release.digest_file(path)}
        return path

    def fill_reviews(self):
        current = {name.removeprefix('magazine_'): record['details'] for name, record in self.reviews.items()}
        workflows = [dict(name=name, status='completed', conclusion='success', headSha=COMMIT,
            url=f'https://github.com/jeresaf/mukyakazze/actions/runs/{i}') for i, name in enumerate(sorted(magazine.WORKFLOWS), 1)]
        current['qualification']['hosted_run'] = next(item['url'] for item in workflows if item['name']=='End-to-end magazine qualification')
        self.add_attachment('qualification', 'hosted_workflows', workflows)
        editions = [dict(revision=i, pages=6, manifest=str(i)*64, bytes=2048,
            files={'magazine.pdf':'a'*64, 'page-01.png':'b'*64},
            decisions=['authorize', 'prepare', 'release', 'request'] + (['supersede'] if i==1 else []),
            job_state='EXPIRED' if i==1 else 'SUCCEEDED', custody_state='WITHDRAWN' if i==1 else 'AVAILABLE',
            publication_state='SUPERSEDED' if i==1 else 'RELEASED') for i in (1, 2)]
        self.add_attachment('qualification', 'acceptance', dict(commit=COMMIT, renderer_image='sha256:'+'a'*64,
            verified_occurrences=11, editions=editions, publication_downloads=4, privileged_mfa=True,
            sensitive_operation_step_up=True))
        self.add_attachment('qualification', 'visual', dict(dimensions_px=[1080,1350], dimensions_pt=[810,1012.5],
            over_roster_ceiling_rejected=True, browser_editions=[{'revision':i,'pages':6} for i in (1, 2)],
            profiles={'minimum':{'pages':5,'maximum_pixel_delta_fraction':0},'typical':{'pages':7},
                      'content_ceiling':{'pages':58}}))
        self.add_attachment('qualification', 'recovery', dict(restored_versions=2, ciphertext_corruption_rejected=True,
            missing_artifact_rejected=True, cleared_sessions=True, preserved_artifact_hashes=True,
            quarantine_and_interruption_confirmed=True, authentication_state_quarantined=True, post_snapshot_replayed=[
                'withdrawal', 'recipient_revocation', 'editorial_approval_change', 'account_session_change']))
        current['runtime'].update(mode='preview', custody_capacity_mib=1024, preview_retention_days=30,
            **{name+'_image':'sha256:'+'b'*64 for name in ('admin','web','renderer','dispatcher')},
            **dict.fromkeys(('web_custody_read_only','web_docker_unavailable','isolated_renderer','separate_operator',
                'restricted_runtime_database','https_verified','production_receipts_disabled','anonymous_access_denied',
                'cross_account_access_denied','cold_start_probe_passed','privileged_mfa_enforced',
                'sensitive_operation_step_up_verified'), True))
        self.add_attachment('runtime', 'target_performance', dict(source_commit=COMMIT, target=TARGET,
            seed_occurrences=50000, concurrent_sessions=50, duration_seconds=120, correctness_passed=True,
            administrative_p95_ms=dict.fromkeys(magazine.ADMIN_BUDGETS, 200)))
        current['backup_retention'].update(rpo_minutes=60,rto_minutes=120,backup_interval_minutes=30,observed_rpo_minutes=18,
            observed_rto_minutes=20,offsite_retention_days=90,preview_retention_days=30,restore_tested_at=self.date,
            **dict.fromkeys(('joint_encrypted_backup','immutability_tested','independent_restore_host','keys_separated',
                'copied_sessions_cleared','publication_quarantine_verified','publication_references_preserved'), True))
        current['monitoring'].update(dashboard='fixture-dashboard',incident_owner='fixture-on-call',
            alerts={name:dict(threshold=1,unit=unit,owner='fixture-on-call',severity='page',tested_at=self.date)
                    for name, unit in magazine.ALERT_UNITS.items()})
        current['rollback'].update(operator='fixture-operations',tested_at=self.date,
            **dict.fromkeys(('previous_images_pinned','application_rollback_rehearsed','joint_restore_rehearsed',
                 'schema_compatibility_verified','release_abort_exercised','destructive_migration_reversal_disabled'), True))
        current['governance'].update(delivery_policy='simulation_only',release_scope='private_preview_operations',
            approvals={role:dict(principal=person,decision='approved_for_owner_review',approved_at=self.date)
                for role, person in {'release_owner':'fixture-owner','security_reviewer':'fixture-security',
                  'editorial_owner':'fixture-editor','infrastructure_operator':'fixture-operations'}.items()})
        self.manifest['gates']['magazine_governance']['reviewer'] = 'fixture-owner'
        self.manifest['gates']['magazine_runtime']['reviewer'] = 'fixture-security'
        for gate, refs in {
            'runtime': ('runtime_probe','image_provenance'),
            'backup_retention': ('approved_retention_and_objectives','offsite_immutability_probe','independent_restore_report'),
            'monitoring': ('alert_delivery_record','monitoring_and_incident_runbook'),
            'rollback': ('rollback_runbook','rollback_rehearsal'), 'governance': magazine.APPROVERS,
        }.items():
            for name in refs:
                self.add_attachment(gate, name)

    def save(self):
        for name, document in self.reviews.items():
            write(self.root/(name+'.json'), document)
        self.refresh()

    def verify(self):
        return release.verify_bundle(self.root, COMMIT, TARGET, release.load_performance_evaluator(), now=self.now)

    def test_magazine_profile_extends_original_twelve_gates(self):
        result = self.verify()
        self.assertEqual(result['gate_count'], 18)
        self.assertEqual(result['profile'], 'magazine')
        self.assertIs(result['deployment_authorized'], False)

    def test_legacy_bundle_is_insufficient_by_default(self):
        self.manifest['format'] = 1
        self.manifest['gates'] = {name:self.manifest['gates'][name] for name in release.GATES}
        self.save()
        with self.assertRaisesRegex(ValueError, 'Release identity'):
            self.verify()

    def test_review_and_controls_reject_wrong_values(self):
        changes = [
            ('magazine_runtime', lambda doc: doc.update(scope='synthetic')),
            ('magazine_runtime', lambda doc: doc.update(source_commit='b'*40)),
            ('magazine_runtime', lambda doc: doc['details'].update(production_receipts_disabled=False)),
            ('magazine_runtime', lambda doc: doc['details'].update(web_custody_read_only=False)),
            ('magazine_runtime', lambda doc: doc['details'].update(renderer_image='renderer:latest')),
            ('magazine_monitoring', lambda doc: doc['details']['alerts'].pop('monitor_silence')),
            ('magazine_monitoring', lambda doc: doc['details']['alerts']['backup_freshness'].update(threshold=61)),
            ('magazine_backup_retention', lambda doc: doc['details'].update(backup_interval_minutes=61)),
            ('magazine_backup_retention', lambda doc: doc['details'].update(observed_rto_minutes=121)),
            ('magazine_backup_retention', lambda doc: doc['details'].update(preview_retention_days=31)),
            ('magazine_backup_retention', lambda doc: doc['details'].update(restore_tested_at='2026-09-01T00:00:00Z')),
            ('magazine_rollback', lambda doc: doc['details'].update(operator='other')),
            ('magazine_rollback', lambda doc: doc['details'].update(joint_restore_rehearsed=False)),
            ('magazine_governance', lambda doc: doc['details'].update(delivery_policy='live')),
            ('magazine_governance', lambda doc: doc['details']['approvals']['editorial_owner'].update(principal='FIXTURE-OWNER')),
            ('magazine_governance', lambda doc: doc.update(reviewed_at='2026-12-10T12:00:00Z')),
        ]
        for gate, change in changes:
            with self.subTest(gate=gate, check=changes.index((gate, change))):
                before = json.loads(json.dumps(self.reviews[gate]))
                change(self.reviews[gate])
                self.save()
                try:
                    with self.assertRaises(ValueError):
                        self.verify()
                finally:
                    self.reviews[gate] = before

    def test_raw_report_flags_do_not_override_budget(self):
        doc = self.reviews['magazine_runtime']
        file = self.root/doc['attachments']['target_performance']['path']
        body = release.read_json(file)
        body['administrative_p95_ms']['listing'] = 500
        self.add_attachment('runtime', 'target_performance', body)
        self.save()
        with self.assertRaisesRegex(ValueError, 'original latency budgets'):
            self.verify()

    def test_hosted_workflow_requires_exact_commit_and_success(self):
        ref = self.reviews['magazine_qualification']['attachments']['hosted_workflows']
        runs = release.read_json(self.root/ref['path'])
        runs[0]['headSha'] = 'b'*40
        self.add_attachment('qualification', 'hosted_workflows', runs)
        self.save()
        with self.assertRaisesRegex(ValueError, 'Unqualified hosted workflow'):
            self.verify()

    def test_modified_attachment_rejected(self):
        ref = self.reviews['magazine_rollback']['attachments']['rollback_rehearsal']
        (self.root/ref['path']).write_text('Modified evidence', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            self.verify()

    def test_hardlinked_attachments_rejected(self):
        refs = self.reviews['magazine_rollback']['attachments']
        original = self.root/refs['rollback_runbook']['path']
        alias = self.root/refs['rollback_rehearsal']['path']
        alias.unlink()
        alias.hardlink_to(original)
        refs['rollback_rehearsal']['sha256'] = release.digest_file(alias)
        self.save()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.verify()

    def test_attachment_reuse_rejected(self):
        refs = self.reviews['magazine_rollback']['attachments']
        refs['rollback_rehearsal'] = refs['rollback_runbook']
        self.save()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.verify()


if __name__ == '__main__': unittest.main()
