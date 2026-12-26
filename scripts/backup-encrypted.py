#!/usr/bin/env python3
"""Linux backup transport: pg_dump -> age -> verified rclone object pair.
No restore into a database, remote deletion, or private keys on the backup host.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

TIMEOUT = 3600
ID = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{32}')
DIGEST = re.compile(r'[0-9a-f]{64}')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decode_record(raw):
    """Require a single interpretation of recovery metadata at every object level."""
    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            require(key not in fields, 'Duplicate recovery record field')
            fields[key] = value
        return fields

    def finite_number(token):
        value = float(token)
        require(math.isfinite(value), 'Non-finite recovery record number')
        return value

    try:
        data = json.loads(raw, object_pairs_hook=unique_fields, parse_constant=finite_number,
                          parse_float=finite_number)
    except RecursionError as exc:
        raise ValueError('Excessive recovery record nesting') from exc
    require(isinstance(data, dict), 'Expected recovery record object')
    return data


def remote_prefix(value):
    require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]*:[A-Za-z0-9_./-]+', value or '')
            and not any(x in ('.', '..') for x in value.split(':', 1)[1].split('/')),
            'Configure a named rclone remote and backup prefix')
    return value.rstrip('/')


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def manifest_for(backup_id, path):
    return {'format': 1, 'backup_id': backup_id, 'ciphertext_bytes': path.stat().st_size,
            'sha256': file_digest(path)}


def validate_manifest(backup_id, manifest):
    require(isinstance(manifest, dict) and set(manifest) == {'format','backup_id','ciphertext_bytes','sha256'},
            'Invalid backup manifest')
    require(type(manifest['format']) is int and manifest['format'] == 1
            and manifest['backup_id'] == backup_id and type(manifest['ciphertext_bytes']) is int
            and manifest['ciphertext_bytes'] > 0, 'Encrypted backup integrity mismatch')


def verify_manifest(backup_id, manifest, path):
    validate_manifest(backup_id, manifest)
    require(manifest == manifest_for(backup_id, path), 'Encrypted backup integrity mismatch')


def run(args, **kwargs):
    # Do not print command output or arguments: tool diagnostics can include deployment details.
    try:
        subprocess.run(args, check=True, timeout=TIMEOUT, stderr=subprocess.DEVNULL, **kwargs)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError(f'{args[0]} failed; consult restricted operator diagnostics') from None


def encrypt_dump(database, recipient, path):
    with path.open('xb') as output:
        dump = subprocess.Popen(['pg_dump','--no-password','--format=custom','--dbname',database],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            run(['age','--encrypt','--recipient',recipient], stdin=dump.stdout, stdout=output)
            dump.stdout.close()
            require(dump.wait(timeout=TIMEOUT) == 0, 'pg_dump failed; backup not published')
        finally:
            dump.stdout.close()
            if dump.poll() is None:
                dump.kill(); dump.wait()
    require(path.stat().st_size > 0, 'Empty encrypted backup')


def transfer(source, destination, *, immutable=False):
    args = ['rclone','copyto','--retries','1','--low-level-retries','1']
    if immutable:
        args.append('--immutable')
    run([*args, str(source), str(destination)], stdout=subprocess.DEVNULL)


def encrypt_custody(database, recipient, path):
    manage = Path(__file__).resolve().parents[1] / 'backend' / 'manage.py'
    source = path.parent / 'private-recovery.tar'
    env = {**os.environ, 'POSTGRES_DB': database}
    for source_key, dest_key in (('PGHOST', 'POSTGRES_HOST'), ('PGPORT', 'POSTGRES_PORT'),
                                 ('PGUSER', 'POSTGRES_USER'), ('PGPASSWORD', 'POSTGRES_PASSWORD')):
        if source_key in env:
            env[dest_key] = env[source_key]
    env.setdefault('DJANGO_SECRET_KEY', uuid.uuid4().hex + uuid.uuid4().hex)
    env.setdefault('POSTGRES_PASSWORD', '')  # libpq can use the dedicated PGPASSFILE
    run([sys.executable, str(manage), 'artifact_custody', 'pack', str(source)], env=env, stdout=subprocess.DEVNULL)
    try:
        with source.open('rb') as data, path.open('xb') as output:
            run(['age','--encrypt','--recipient',recipient], stdin=data, stdout=output)
    finally:
        source.unlink(missing_ok=True)
    require(path.stat().st_size > 0, 'Empty encrypted backup')


def publish_encrypted(prefix, backup_id, encrypted, work, *, uploaded=lambda: None):
    evidence = manifest_for(backup_id, encrypted)
    manifest, check, check_manifest = (work / name for name in ('manifest.json','readback.age','readback.json'))
    manifest.write_text(json.dumps(evidence, sort_keys=True)+'\n', encoding='utf-8')
    target = f'{prefix}/{backup_id}'
    transfer(encrypted, target+'.dump.age', immutable=True)
    uploaded()
    transfer(target+'.dump.age', check)
    verify_manifest(backup_id, evidence, check)
    # Publish the completion marker after comparing the remote ciphertext.
    transfer(manifest, target+'.json', immutable=True)
    transfer(target+'.json', check_manifest)
    require(check_manifest.read_bytes() == manifest.read_bytes(), 'Remote manifest mismatch')
    return evidence


def create_backup(prefix, database, recipient, *, encrypt=None):
    require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,62}', database or ''), 'Set explicit PGDATABASE name')
    require(re.fullmatch(r'age1[0-9a-z]{58}', recipient or ''), 'Set native age public recipient')
    backup_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='muk-encrypted-') as directory:
        root = Path(directory)
        encrypted = root / 'dump.age'
        (encrypt or encrypt_dump)(database, recipient, encrypted)
        return publish_encrypted(prefix, backup_id, encrypted, root)


def fetch_backup(prefix, backup_id, destination, *, staging=None):
    require(ID.fullmatch(backup_id), 'Invalid backup ID')
    require(not destination.exists(), 'Refusing to overwrite existing destination')
    with tempfile.TemporaryDirectory(prefix='muk-fetch-', dir=staging) as directory:
        root = Path(directory)
        manifest, encrypted = root/'manifest.json', root/'dump.age'
        target = f'{prefix}/{backup_id}'
        transfer(target+'.json', manifest)
        require(manifest.stat().st_size <= 4096, 'Invalid manifest size')
        evidence = decode_record(manifest.read_text(encoding='utf-8'))
        transfer(target+'.dump.age', encrypted)
        verify_manifest(backup_id, evidence, encrypted)
        with destination.open('xb') as output:
            try:
                os.chmod(destination, 0o600)
                with encrypted.open('rb') as source:
                    shutil.copyfileobj(source, output)
                output.flush(); os.fsync(output.fileno())
            except BaseException:
                output.close(); destination.unlink(); raise
    return evidence


def receipt_age(receipt, now):
    require(isinstance(receipt, dict) and set(receipt) == {
        'format', 'kind', 'backup_id', 'ciphertext_bytes', 'sha256', 'verified_at',
    } and type(receipt['format']) is int and receipt['format'] == 1 and receipt['kind'] == 'coordinated_custody',
        'Expected a coordinated backup completion receipt')
    require(isinstance(receipt['backup_id'], str) and ID.fullmatch(receipt['backup_id'])
            and type(receipt['ciphertext_bytes']) is int and receipt['ciphertext_bytes'] > 0
            and isinstance(receipt['sha256'], str) and DIGEST.fullmatch(receipt['sha256'])
            and isinstance(receipt['verified_at'], str) and receipt['verified_at'].endswith('Z'),
            'Invalid completion receipt')
    started = datetime.strptime(receipt['backup_id'].split('-')[0], '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
    verified = datetime.fromisoformat(receipt['verified_at'])
    require(started <= verified <= now, 'Completion receipt has an invalid timeline')
    return (now - started).total_seconds()


def read_receipt(path):
    require(not path.is_symlink() and path.is_file(), 'Completion receipt is missing or unsafe')
    with path.open('rb') as stream:
        data = stream.read(4097)
    require(len(data) <= 4096, 'Oversized completion receipt')
    return decode_record(data.decode('utf-8'))


def write_custody_receipt(path, evidence, now):
    directory = path.parent
    require(path.is_absolute() and directory.resolve(strict=True) == directory and not path.is_symlink(),
            'Use a canonical private completion receipt path')
    if os.name == 'posix':
        require(not directory.stat().st_mode & 0o077, 'Completion receipt directory must be private')
    receipt = {**evidence, 'kind': 'coordinated_custody', 'verified_at': now.isoformat().replace('+00:00', 'Z')}
    receipt_age(receipt, now)
    with tempfile.TemporaryDirectory(prefix='.receipt-', dir=directory) as scratch:
        staged = Path(scratch) / 'receipt'
        with staged.open('x', encoding='utf-8') as stream:
            os.chmod(staged, 0o600)
            json.dump(receipt, stream, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, path)
        if os.name == 'posix':
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def check_custody_receipt(path, max_age_minutes, now):
    require(type(max_age_minutes) is int and 1 <= max_age_minutes <= 525600, 'Invalid backup freshness limit')
    age = receipt_age(read_receipt(path), now)
    require(age <= max_age_minutes * 60, 'Coordinated backup is older than the approved freshness limit')
    return {'status': 'fresh', 'age_seconds': int(age)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('backup')
    custody = commands.add_parser('backup-custody')
    custody.add_argument('--completion-receipt', type=Path)
    check = commands.add_parser('check-custody-receipt')
    check.add_argument('path', type=Path)
    check.add_argument('--max-age-minutes', type=int, required=True)
    fetch = commands.add_parser('fetch'); fetch.add_argument('backup_id'); fetch.add_argument('destination', type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command == 'check-custody-receipt':
            print(json.dumps(check_custody_receipt(args.path, args.max_age_minutes, datetime.now(timezone.utc)), sort_keys=True))
            return
        prefix = remote_prefix(os.getenv('MUK_BACKUP_REMOTE'))
        if args.command == 'backup':
            result = create_backup(prefix, os.getenv('PGDATABASE'), os.getenv('MUK_BACKUP_RECIPIENT'))
        elif args.command == 'backup-custody':
            result = create_backup(prefix, os.getenv('PGDATABASE'), os.getenv('MUK_BACKUP_RECIPIENT'), encrypt=encrypt_custody)
            if args.completion_receipt:
                write_custody_receipt(args.completion_receipt, result, datetime.now(timezone.utc))
        else:
            result = fetch_backup(prefix, args.backup_id, args.destination)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError):
        # Generic failure avoids leaking storage or database details into scheduled logs.
        parser.exit(1, 'Backup transport failed; no success claim. Inspect restricted operator diagnostics.\n')


if __name__ == '__main__':
    main()
