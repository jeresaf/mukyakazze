"""Qualify immutable S3-compatible versions independently of the rclone writer."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

from catalogue import (chosen, decode_record, durable, parse_time, protected, read, recovery_digest,
                       require, signed_proof, sync_directory, transport, utc, valid_version)


def endpoint_args():
    value = os.getenv('MUK_OBJECT_ENDPOINT', '')
    if not value:
        return []
    url = urlsplit(value)
    private_fixture = (os.environ.get('GITHUB_ACTIONS') == 'true' and url.hostname == '127.0.0.1' and url.port)
    require(url.hostname and url.scheme in ('http', 'https') and not any((url.username, url.password, url.query, url.fragment))
            and url.path in ('', '/') and (url.scheme == 'https' or private_fixture), 'Object store requires HTTPS')
    return ['--endpoint-url', value]


def api(operation, *args):
    return decode_record(subprocess.run(['aws', *endpoint_args(), '--no-cli-pager', '--output', 'json', 's3api', operation, *args],
        check=True, timeout=3600, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout)


def keys(remote, backup_id):
    path = transport.remote_prefix(remote).split(':', 1)[1]
    bucket, _, prefix = path.partition('/')
    require(re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]', bucket), 'Expected explicit versioned bucket')
    base = f'{prefix}/{backup_id}' if prefix else backup_id
    return bucket, base+'.dump.age', base+'.json'


def compare(record, remote, stage, *, versions=None, destination=None):
    import hashlib
    require(hashlib.sha256(transport.remote_prefix(remote).encode()).hexdigest() == record['binding']['remote_sha256'],
            'Object prefix does not bind the recovery point')
    bucket, encrypted, marker = keys(remote, record['backup_id'])
    if destination is not None:
        chosen(record)
        proof = record['retention']
        require(versions == [proof['archive_version'], proof['marker_version']],
                'Fetch requires the pinned versions')
        signed_until = parse_time(proof['retained_until'])
    outcome = []
    with tempfile.TemporaryDirectory(dir=stage, prefix='.lock-check-') as directory:
        files = [Path(directory)/'archive.age', Path(directory)/'marker.json']
        for index, (key, path) in enumerate(zip((encrypted, marker), files)):
            args = ['--bucket', bucket, '--key', key]
            if versions:
                version = versions[index]
            else:
                version = api('head-object', *args)['VersionId']
            require(valid_version(version), 'Missing object version')
            version_args = [*args, '--version-id', version]
            status = api('get-object-retention', *version_args)['Retention']
            ends = parse_time(status['RetainUntilDate'])
            require(status['Mode'] == 'COMPLIANCE' and ends > utc(), 'Object version lacks active compliance retention')
            if destination is not None:
                require(ends >= signed_until, 'Object retention shorter than signed minimum')
            header = api('head-object', *version_args)
            expected = record['ciphertext']['ciphertext_bytes'] if index == 0 else 4096
            length = header['ContentLength']
            require(type(length) is int and 0 < length <= expected and (index or length == expected),
                    'Object version size differs')
            api('get-object', *version_args, str(path))
            require(path.stat().st_size == length, 'Downloaded object size differs')
            outcome.append((version, ends))
        transport.verify_manifest(record['backup_id'], record['ciphertext'], files[0])
        # Python equality alone accepts true and 1.0 for the integer format.
        marker_data = transport.read_receipt(files[1])
        transport.validate_manifest(record['backup_id'], marker_data)
        require(marker_data == record['ciphertext'], 'Conflicting completion marker')
        retained_until = min(row[1] for row in outcome)
        # Downloads and hashing may outlast either lock. An extension at the
        # provider does not extend the independent authority's signed deadline.
        require(retained_until > utc(), 'Object retention expired during verification')
        if destination is not None:
            protected(destination.parent, directory=True)
            with files[0].open('rb') as handle:
                os.fsync(handle.fileno())
            chosen(record)
            os.link(files[0], destination)
            sync_directory(destination.parent)
    return {'backup_id': record['backup_id'], 'catalogue_sha256': recovery_digest(record),
            'archive_version': outcome[0][0], 'marker_version': outcome[1][0], 'mode': 'COMPLIANCE',
            'retained_until': retained_until.isoformat()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('proof','fetch'))
    p.add_argument('record', type=Path)
    p.add_argument('staging', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--proof', type=Path)
    p.add_argument('--retention-key', type=Path)
    a = p.parse_args()
    os.umask(0o077)
    try:
        record = read(a.record)
        stage = protected(a.staging, directory=True)
        remote = os.environ['MUK_BACKUP_REMOTE']
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a fresh output path')
        protected(a.output.parent, directory=True)
        if a.action == 'proof':
            chosen(record, retained=False)
            durable(a.output, compare(record, remote, stage))
        else:
            chosen(record)
            proof = signed_proof(a.proof, a.retention_key)
            require(proof == record['retention'] and proof['catalogue_sha256'] == recovery_digest(record),
                    'Wrong recovery-point signature')
            compare(record, remote, stage, versions=[proof['archive_version'],proof['marker_version']], destination=a.output)
        print('{"status":"verified"}')
    except (AttributeError, ValueError, OSError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError):
        p.exit(1, 'Immutable recovery operation refused or failed.\n')


if __name__ == '__main__':
    main()
