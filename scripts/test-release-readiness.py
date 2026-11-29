"""Synthetic evidence only. No deployment, Docker, network or real database."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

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


class GateTests(unittest.TestCase):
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
        return release.verify_bundle(self.root, COMMIT, TARGET, release.load_performance_evaluator())

    def test_complete_bundle_is_review_only(self):
        self.assertEqual(self.verify()['status'], 'READY_FOR_OWNER_REVIEW')
        self.assertIs(self.verify()['deployment_authorized'], False)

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


if __name__ == '__main__': unittest.main()
