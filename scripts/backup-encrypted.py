#!/usr/bin/env python3
"""Linux backup transport: pg_dump -> age -> verified rclone object pair.
No restore into a database, remote deletion, or private keys on the backup host.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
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


def require(condition, message):
    if not condition:
        raise ValueError(message)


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


def verify_manifest(backup_id, manifest, path):
    require(isinstance(manifest, dict) and set(manifest) == {'format','backup_id','ciphertext_bytes','sha256'},
            'Invalid backup manifest')
    require(type(manifest['format']) is int and manifest['format'] == 1
            and manifest['backup_id'] == backup_id and type(manifest['ciphertext_bytes']) is int
            and manifest['ciphertext_bytes'] > 0
            and manifest == manifest_for(backup_id, path), 'Encrypted backup integrity mismatch')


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
    with source.open('rb') as data, path.open('xb') as output:
        run(['age','--encrypt','--recipient',recipient], stdin=data, stdout=output)
    require(path.stat().st_size > 0, 'Empty encrypted backup')


def create_backup(prefix, database, recipient, *, encrypt=None):
    require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,62}', database or ''), 'Set explicit PGDATABASE name')
    require(re.fullmatch(r'age1[0-9a-z]{58}', recipient or ''), 'Set native age public recipient')
    backup_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='muk-encrypted-') as directory:
        root = Path(directory)
        encrypted, manifest, check = (root / name for name in ('dump.age','manifest.json','readback.age'))
        (encrypt or encrypt_dump)(database, recipient, encrypted)
        evidence = manifest_for(backup_id, encrypted)
        manifest.write_text(json.dumps(evidence, sort_keys=True)+'\n', encoding='utf-8')
        target = f'{prefix}/{backup_id}'
        transfer(encrypted, target+'.dump.age', immutable=True)
        transfer(target+'.dump.age', check)
        verify_manifest(backup_id, evidence, check)
        # Manifest is the completion marker, published only after remote byte verification.
        transfer(manifest, target+'.json', immutable=True)
        check_manifest = root / 'readback.json'
        transfer(target+'.json', check_manifest)
        require(check_manifest.read_bytes() == manifest.read_bytes(), 'Remote manifest mismatch')
    return evidence


def fetch_backup(prefix, backup_id, destination):
    require(ID.fullmatch(backup_id), 'Invalid backup ID')
    require(not destination.exists(), 'Refusing to overwrite existing destination')
    with tempfile.TemporaryDirectory(prefix='muk-fetch-') as directory:
        root = Path(directory)
        manifest, encrypted = root/'manifest.json', root/'dump.age'
        target = f'{prefix}/{backup_id}'
        transfer(target+'.json', manifest)
        require(manifest.stat().st_size <= 4096, 'Invalid manifest size')
        evidence = json.loads(manifest.read_text(encoding='utf-8'))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('backup')
    commands.add_parser('backup-custody')
    fetch = commands.add_parser('fetch'); fetch.add_argument('backup_id'); fetch.add_argument('destination', type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        prefix = remote_prefix(os.getenv('MUK_BACKUP_REMOTE'))
        if args.command == 'backup':
            result = create_backup(prefix, os.getenv('PGDATABASE'), os.getenv('MUK_BACKUP_RECIPIENT'))
        elif args.command == 'backup-custody':
            result = create_backup(prefix, os.getenv('PGDATABASE'), os.getenv('MUK_BACKUP_RECIPIENT'), encrypt=encrypt_custody)
        else:
            result = fetch_backup(prefix, args.backup_id, args.destination)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError):
        # Generic failure avoids leaking storage or database details into scheduled logs.
        parser.exit(1, 'Backup transport failed; no success claim. Inspect restricted operator diagnostics.\n')


if __name__ == '__main__':
    main()
