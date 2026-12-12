#!/usr/bin/env python3
"""Offline admin release evidence preflight; never deploys or grants approval."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

# Each gate requires independent human review of evidence for the same release
# commit and target. A digest binds bytes, not authenticity or truth.
GATES = (
    'functional_ci', 'https_and_runtime_acl', 'dependency_and_image_supply_chain',
    'controlled_performance', 'target_topology_performance', 'migration_and_rollback_rehearsal',
    'offsite_backup_and_independent_restore', 'tls_renewal_and_network_policy',
    'privileged_mfa_and_account_recovery', 'accessibility_and_staff_uat',
    'privacy_retention_and_media_rights', 'operations_monitoring_and_incident_response',
)
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')
MAX_JSON = 8 * 1024 * 1024
MAGAZINE_GATES = (
    'magazine_qualification', 'magazine_runtime', 'magazine_monitoring',
    'magazine_backup_retention', 'magazine_rollback', 'magazine_governance',
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON field')
        result[key] = value
    return result


def read_json(path, *, expected_digest=None):
    require(path.is_file(), 'Missing JSON evidence')
    with path.open('rb') as stream:
        data = stream.read(MAX_JSON + 1)
    require(0 < len(data) <= MAX_JSON, 'Missing or oversized JSON evidence')
    if expected_digest is not None:
        require(hashlib.sha256(data).hexdigest() == expected_digest, 'JSON evidence digest mismatch')
    def invalid_constant(_):
        raise ValueError('Non-finite JSON number')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique_pairs,
                      parse_constant=invalid_constant)


def evidence_file(root, relative):
    require(isinstance(relative, str) and relative and not any(c in relative for c in '\\:\x00'),
            'Evidence must use a relative POSIX path')
    path = Path(relative)
    require(not path.is_absolute() and all(p not in ('.', '..') for p in relative.split('/')),
            'Unsafe evidence path')
    require(all(relative.split('/')), 'Empty evidence path segment')
    target = root
    for part in path.parts:
        target /= part
        require(not target.is_symlink(), 'Symlink evidence not permitted')
    require(target.is_file() and target.resolve().is_relative_to(root), 'Evidence file missing or outside bundle')
    return target


def digest_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load_performance_evaluator():
    spec = importlib.util.spec_from_file_location('controlled_performance',
        Path(__file__).with_name('qualify-controlled-performance.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.evaluate


def verify_performance(root, commit, evaluate):
    index = read_json(evidence_file(root, 'performance/index.json'))
    names = ['summary.json', 'run-1.json', 'run-2.json', 'run-3.json']
    require(isinstance(index, dict) and set(index) == set(names), 'Incomplete performance digest index')
    for name in names:
        require(digest_file(evidence_file(root, 'performance/'+name)) == index[name],
                'Controlled evidence digest mismatch')
    summary = read_json(evidence_file(root, 'performance/summary.json'))
    require(isinstance(summary, dict), 'Invalid controlled summary')
    require(all(summary.get(k) == v for k, v in {
        'source_commit': commit, 'environment': 'controlled-local-docker', 'profile': 'scale',
        'server': '4x4', 'gin_fastupdate': 'off', 'repetitions': 3,
        'app_cpus': 4, 'db_cpus': 2, 'app_memory': '4g', 'db_memory': '2g', 'db_shm': '256m',
    }.items()) and summary.get('qualified') is True, 'Controlled performance summary not qualified')
    for field, minimum in [('docker_engine_cpus', 6), ('docker_engine_memory_bytes', 8*1024**3)]:
        v = summary.get(field)
        require(type(v) is int and v >= minimum, 'Insufficient documented hardware')
    for field in ('app_image_id', 'postgres_image_id'):
        require(isinstance(summary.get(field), str) and re.fullmatch(r'sha256:[0-9a-f]{64}', summary[field]),
                'Missing measured image identity')
    results = summary.get('results')
    require(isinstance(results, list) and len(results) == 3, 'Three independent results required')
    for index, result in enumerate(results, 1):
        require(isinstance(result, dict) and result.get('replicate') == index and
                result.get('passed') is True and type(result.get('exit_code')) is int and
                result['exit_code'] == 0 and result.get('oom_killed') is False and
                not result.get('cleanup_failed'), 'Failed or incomplete controlled repetition')
        report = read_json(evidence_file(root, f'performance/run-{index}.json'))
        require(evaluate(report, commit, result['exit_code']), 'Controlled workload evidence failed original gates')
        require(isinstance(report.get('gin_index'), dict) and report['gin_index'].get('mode') == 'off',
                'Index configuration mismatch')
        counts = report['mixed'].get('reconciliation')
        require(isinstance(counts, dict) and all(counts.get(k) == 50 for k in (
            'created', 'creation_audits', 'distinct_creation_titles', 'verified',
            'verification_history', 'verification_audits')) and counts.get('final_occurrences') == 50652,
            'Mixed workload reconciliation mismatch')


def verify_bundle(root, commit, target, evaluate, *, profile='magazine', now=None):
    require(profile in ('admin', 'magazine'), 'Unknown release profile')
    require(isinstance(commit, str) and SHA.fullmatch(commit), 'Expected full release commit SHA')
    require(isinstance(target, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}', target),
            'Expected explicit environment identifier')
    root = root.resolve(strict=True)
    manifest = read_json(evidence_file(root, 'release.json'))
    expected_gates = GATES + MAGAZINE_GATES if profile == 'magazine' else GATES
    require(isinstance(manifest, dict) and set(manifest) == {'format','source_commit','target','gates'} and
            type(manifest['format']) is int and manifest['format'] == (2 if profile == 'magazine' else 1) and
            manifest['source_commit'] == commit and manifest['target'] == target, 'Release identity mismatch')
    gates = manifest['gates']
    require(isinstance(gates, dict) and set(gates) == set(expected_gates), 'Missing or unknown release gates')
    # Distinct names can still identify one file through hard links.
    seen = set()

    def reserve(path, message):
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        require(identity not in seen, message)
        seen.add(identity)

    reserve(evidence_file(root, 'release.json'), 'Duplicate manifest')
    for name in ('summary.json', 'run-1.json', 'run-2.json', 'run-3.json'):
        reserve(evidence_file(root, 'performance/' + name), 'Performance files must be distinct')
    paths = {}
    for gate in expected_gates:
        record = gates[gate]
        require(isinstance(record, dict) and set(record) == {'status','reviewer','evidence','sha256'} and
                record['status'] == 'PASS' and isinstance(record['reviewer'], str) and
                bool(record['reviewer'].strip()) and isinstance(record['sha256'], str) and
                DIGEST.fullmatch(record['sha256']), 'Gate not reviewed or malformed: '+gate)
        path = evidence_file(root, record['evidence'])
        require(path.name != 'release.json' and path.stat().st_size > 0,
                'Evidence must be distinct and nonempty: '+gate)
        if gate in MAGAZINE_GATES:
            require(path.stat().st_size <= MAX_JSON, 'Oversized magazine review')
        reserve(path, 'Evidence must be distinct: '+gate)
        require(digest_file(path) == record['sha256'], 'Evidence digest mismatch: '+gate)
        paths[gate] = path
    require(gates['controlled_performance']['evidence'] == 'performance/index.json',
            'Controlled performance review must bind the raw reports')
    verify_performance(root, commit, evaluate)
    if profile == 'magazine':
        spec = importlib.util.spec_from_file_location('magazine_release', Path(__file__).with_name('magazine_release.py'))
        policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(policy)

        def attachment(record, *, machine_readable=False):
            require(isinstance(record, dict) and set(record) == {'path', 'sha256'}
                    and isinstance(record['sha256'], str) and DIGEST.fullmatch(record['sha256']),
                    'Invalid attachment reference')
            path = evidence_file(root, record['path'])
            require(path.name != 'release.json' and 0 < path.stat().st_size <= MAX_JSON,
                    'Attachment must be distinct and bounded')
            reserve(path, 'Attachment must be distinct')
            if machine_readable:
                return read_json(path, expected_digest=record['sha256'])
            require(digest_file(path) == record['sha256'], 'Attachment digest mismatch')

        reviews = {name: (read_json(paths[name], expected_digest=gates[name]['sha256']), gates[name]['reviewer'])
                   for name in MAGAZINE_GATES}
        policy.verify(reviews, commit=commit, target=target, now=now or datetime.now(timezone.utc), attachment=attachment)
    return {'source_commit': commit, 'target': target, 'profile': profile, 'gate_count': len(expected_gates),
            'status': 'READY_FOR_OWNER_REVIEW', 'deployment_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--target', required=True)
    parser.add_argument('--profile', choices=('magazine', 'admin'), default='magazine',
                        help='Use admin only for the legacy admin-only release scope.')
    args = parser.parse_args()
    try:
        result = verify_bundle(args.bundle, args.commit, args.target, load_performance_evaluator(), profile=args.profile)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError):
        # Avoid dumping arbitrary evidence or paths into logs.
        print('BLOCKED: evidence missing, invalid or inconsistent. No deployment authorized.', file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
