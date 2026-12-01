"""Build and verify signed image inventories without a deployment registry."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

REPO = 'jeresaf/mukyakazze'
REF = 'refs/heads/codex/phase-05-admin-production'
WORKFLOW = REPO + '/.github/workflows/infrastructure-qualification.yml'
BASELINE = '86553c1950071a44b290001fc628a205cc2ddd77'
PLATFORM = 'linux/amd64'
COMPONENTS = ('backend', 'admin', 'dispatcher', 'renderer')
MONITORING = ('prometheus', 'alertmanager', 'grafana')
MONITORING_BASELINE = '2805b3602e906c48f8ce610af6515e5c84f3fe71'
SOURCE = re.compile(r'[0-9a-f]{40}\Z')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
PRIVATE_PARTS = {'.git', '.local', '.phase07a-checkout', 'node_modules', '.venv', 'private-workbooks'}
PRIVATE_SUFFIXES = {'.xlsx', '.xlsm', '.key', '.pem', '.p12', '.dump', '.age', '.zip', '.env'}
EVIDENCE = ('oci.tar', 'sbom.json', 'scan.json', 'build.json')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_digest(path):
    with path.open('rb') as handle:
        return 'sha256:' + hashlib.file_digest(handle, 'sha256').hexdigest()


def verified_source(commit, archive):
    require(SOURCE.fullmatch(commit), 'Expected an exact source commit')
    subprocess.run(['git', 'merge-base', '--is-ancestor', BASELINE, commit], check=True)
    records = subprocess.check_output(['git', 'ls-tree', '-r', '-z', commit]).split(b'\0')
    for record in filter(None, records):
        metadata, raw_name = record.split(b'\t', 1)
        path = Path(raw_name.decode('utf-8'))
        require(metadata.startswith((b'100644 blob ', b'100755 blob ')), 'Archive contains a linked or non-file member')
        require(not PRIVATE_PARTS.intersection(path.parts) and path.suffix.lower() not in PRIVATE_SUFFIXES
                and not any(part.startswith('.env') and part != '.env.example' for part in path.parts),
                'Tracked build input violates the private-file policy')
    with archive.open('xb') as handle:
        subprocess.run(['git', 'archive', '--format=tar', commit], stdout=handle, check=True)


def oci_identity(path):
    with tarfile.open(path, 'r:') as archive:
        def entry(name, limit):
            member = archive.getmember(name)
            require(member.isfile() and 0 < member.size <= limit, 'Invalid OCI metadata member')
            with archive.extractfile(member) as handle:
                return handle.read()

        def descriptor(digest):
            require(isinstance(digest, str) and DIGEST.fullmatch(digest), 'Invalid OCI blob digest')
            raw = entry('blobs/sha256/' + digest.split(':')[1], 8 * 1024**2)
            require('sha256:' + hashlib.sha256(raw).hexdigest() == digest, 'OCI descriptor digest mismatch')
            return json.loads(raw)

        index = json.loads(entry('index.json', 1024**2))
        require(len(index['manifests']) == 1, 'Expected exactly one deployable OCI manifest')
        root = index['manifests'][0]['digest']
        image = descriptor(root)
        require('layers' in image and image['layers'], 'OCI image has no layers')
        config_digest = image['config']['digest']
        config = descriptor(config_digest)
        require(f"{config['os']}/{config['architecture']}" == PLATFORM, 'Incorrect OCI platform')
        return root, config_digest


def inspect_scan(path):
    result = json.loads(path.read_bytes())
    require(result.get('SchemaVersion') == 2 and result.get('ArtifactType') == 'container_image'
            and isinstance(result.get('Results'), list) and result['Results'], 'Missing vulnerability scan results')
    findings = set()
    for scope in result['Results']:
        for hit in scope.get('Vulnerabilities') or ():
            if hit['Severity'] in ('HIGH', 'CRITICAL'):
                findings.add((hit['VulnerabilityID'], hit['PkgName'], hit['InstalledVersion'], hit['Severity']))
    return sorted(findings)


def inventory(folder, commit, archive_hash, *, monitoring=False):
    require(SOURCE.fullmatch(commit) and DIGEST.fullmatch(archive_hash), 'Invalid build provenance')
    images = {}
    for name in (*COMPONENTS, *(MONITORING if monitoring else ())):
        paths = {kind: folder / f'{name}.{kind}' for kind in EVIDENCE}
        manifest, config = oci_identity(paths['oci.tar'])
        metadata = json.loads(paths['build.json'].read_bytes())
        require(metadata['containerimage.digest'] == manifest
                and metadata.get('containerimage.config.digest', config) == config, 'Builder and OCI identities differ')
        sbom = json.loads(paths['sbom.json'].read_bytes())
        require(sbom.get('bomFormat') == 'CycloneDX' and sbom.get('components'), 'Missing component inventory')
        images[name] = {'manifest': manifest, 'config': config,
                        'files': {kind: file_digest(path) for kind, path in paths.items()},
                        'findings': inspect_scan(paths['scan.json'])}
    body = {'format': 1, 'repository': REPO, 'source_commit': commit, 'source_ref': REF, 'platform': PLATFORM,
            'source_archive': archive_hash, 'images': images}
    if monitoring:
        body['monitoring_images'] = {name: images.pop(name) for name in MONITORING}
    return body


def verify(folder, commit):
    require(SOURCE.fullmatch(commit), 'Expected an exact reviewed commit')
    manifest = folder / 'release.json'
    subprocess.run(['gh', 'attestation', 'verify', str(manifest), '--bundle', str(folder / 'provenance.jsonl'),
                    '--repo', REPO, '--signer-workflow', WORKFLOW, '--source-ref', REF, '--source-digest', commit,
                    '--deny-self-hosted-runners', '--format', 'json'], check=True, stdout=subprocess.DEVNULL)
    body = json.loads(manifest.read_bytes())
    monitoring = 'monitoring_images' in body
    require(commit in (BASELINE, MONITORING_BASELINE) or monitoring or subprocess.run(
        ['git', 'merge-base', '--is-ancestor', MONITORING_BASELINE, commit], stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL).returncode == 1, 'Monitoring image evidence is required')
    current = inventory(folder, commit, body['source_archive'], monitoring=monitoring)
    require(json.loads(json.dumps(current)) == body, 'Release evidence or image bytes differ from the signature')
    return body


def security_review(record, manifest, *, now=None):
    """Require exact, expiring and independently signed dispositions for severe findings."""
    now = now or datetime.now(UTC)
    images = {**manifest['images'], **manifest.get('monitoring_images', {})}
    expected = {(name, *item) for name, image in images.items() for item in image['findings']}
    require(record.get('source_commit') == manifest['source_commit'], 'Security review/source mismatch')
    review = record['exceptions']
    accepted = set()
    for item in review:
        require(set(item) == {'image', 'finding', 'reason', 'expires_at'} and isinstance(item['reason'], str)
                and item['reason'].strip(), 'Malformed exception')
        expires = datetime.fromisoformat(item['expires_at'])
        require(expires.tzinfo is not None and now < expires, 'Expired exception')
        accepted.add((item['image'], *item['finding']))
    require(len(accepted) == len(review) and accepted == expected, 'Reviewed vulnerability set differs from the scan')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('archive', 'record', 'verify'))
    parser.add_argument('commit')
    parser.add_argument('path', type=Path)
    parser.add_argument('--archive-sha')
    parser.add_argument('--monitoring', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'archive':
            verified_source(args.commit, args.path)
        elif args.command == 'record':
            body = inventory(args.path, args.commit, args.archive_sha or '', monitoring=args.monitoring)
            with (args.path / 'release.json').open('x', encoding='utf-8') as handle:
                json.dump(body, handle, indent=2, sort_keys=True)
        else:
            body = verify(args.path, args.commit)
            images = {**body['images'], **body.get('monitoring_images', {})}
            print(json.dumps({'commit': args.commit, 'digests': {k: v['manifest'] for k, v in images.items()}}))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, tarfile.TarError):
        parser.exit(1, 'Image evidence verification failed.\n')


if __name__ == '__main__':
    main()
