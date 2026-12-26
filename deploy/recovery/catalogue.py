"""Durable backup lifecycle. Backup operators have no decryption or retention authority."""
import argparse
from contextlib import contextmanager
from datetime import UTC, datetime
import fcntl
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from time import monotonic
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
spec = spec_from_file_location('backup_transport', ROOT / 'scripts/backup-encrypted.py')
transport = module_from_spec(spec)
spec.loader.exec_module(transport)
require = transport.require
SHA = re.compile(r'[a-f0-9]{40}\Z')
DIGEST = re.compile(r'sha256:[a-f0-9]{64}\Z')
KINDS = {'admin': 'postgres', 'preview': 'coordinated_custody'}
STATES = {'started', 'interrupted', 'uploaded', 'verified', 'retained', 'expired'}
MAX_RECORD = 16384


def utc():
    return datetime.now(UTC).replace(microsecond=0)


def stamp():
    return utc().isoformat().replace('+00:00', 'Z')


def parse_time(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, 'Expected timestamp with offset')
    return parsed


def protected(path, *, directory=False):
    require(path.is_absolute() and path.resolve(strict=True) == path and
            (path.is_dir() if directory else path.is_file()), 'Expected a canonical protected path')
    mode = stat.S_IMODE(path.stat().st_mode)
    require(not mode & (0o077 if directory else 0o022), 'Unsafe backup filesystem permissions')
    return path


def read_record_bytes(path):
    protected(path)
    with path.open('rb') as stream:
        raw = stream.read(MAX_RECORD+1)
    require(len(raw) <= MAX_RECORD, 'Oversized catalogue record')
    return raw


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


def read(path):
    return decode_record(read_record_bytes(path))


def durable(path, data):
    parent = path.parent
    with tempfile.NamedTemporaryFile(dir=parent, prefix='.catalogue-', mode='w', encoding='utf-8', delete=False) as out:
        pending = Path(out.name)
        json.dump(data, out, sort_keys=True, separators=(',', ':'))
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())
    try:
        os.replace(pending, path)
        sync_directory(parent)
    finally:
        pending.unlink(missing_ok=True)


def sync_directory(path):
    handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def identity(path, staging, profile):
    data = read(path)
    images = data['images']
    expected = {'backend', 'admin', 'dispatcher', 'renderer'}
    require(set(data) == {'source_commit', 'images'} and SHA.fullmatch(data['source_commit'])
            and set(images) == expected and all(DIGEST.fullmatch(v) for v in images.values()), 'Invalid source/image evidence')
    commit = subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'], stderr=subprocess.DEVNULL, text=True).strip()
    require(commit == data['source_commit'], 'Backup release does not identify this source checkout')
    recipient = os.environ['MUK_BACKUP_RECIPIENT']
    require(re.fullmatch(r'age1[0-9a-z]{58}', recipient), 'Expected native age public recipient')
    database = os.environ['PGDATABASE']
    require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,62}', database), 'Expected explicit database')
    require(os.environ.get('PGSSLMODE') == 'verify-full' or (os.environ.get('GITHUB_ACTIONS') == 'true'
            and database.startswith('muk_07d_') and os.environ.get('PGHOST') == '127.0.0.1'), 'Require verified PostgreSQL TLS')
    prefix = transport.remote_prefix(os.environ['MUK_BACKUP_REMOTE'])
    return {'release': data, 'kind': KINDS[profile], 'profile': profile,
            'recipient_sha256': hashlib.sha256(recipient.encode()).hexdigest(),
            'remote_sha256': hashlib.sha256(prefix.encode()).hexdigest(),
            'staging': str(staging), 'database_sha256': hashlib.sha256(database.encode()).hexdigest()}


def migrations():
    query = "SELECT app, name FROM django_migrations ORDER BY app COLLATE \"C\", name COLLATE \"C\""
    with tempfile.TemporaryFile() as out:
        transport.run(['psql', '-XAtw', '--set=ON_ERROR_STOP=1', '--command', query], stdout=out)
        out.seek(0)
        data = out.read(1024**2+1)
    require(0 < len(data) <= 1024**2, 'Missing or oversized migration inventory')
    return hashlib.sha256(data).hexdigest()


@contextmanager
def locked(root):
    fd = os.open(root / '.catalogue.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def entry(root, backup_id):
    require(transport.ID.fullmatch(backup_id), 'Invalid backup identifier')
    return root / (backup_id+'.json')


def update(path, record, state, **changes):
    require(state in STATES, 'Invalid catalogue state')
    record.update(state=state, updated_at=stamp(), **changes)
    durable(path, record)


def capture(root, staging, bound):
    backup_id = utc().strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex
    record = {'format': 1, 'backup_id': backup_id, 'binding': bound, 'capture_started_at': stamp(), 'attempts': 0}
    path = entry(root, backup_id)
    encrypted = staging / (backup_id+'.age')
    update(path, record, 'started')
    try:
        started = monotonic()
        before = migrations()
        capture_data = transport.encrypt_custody if bound['profile'] == 'preview' else transport.encrypt_dump
        with tempfile.TemporaryDirectory(dir=staging, prefix='.capture-') as temporary:
            candidate = Path(temporary) / 'capture.age'
            capture_data(os.environ['PGDATABASE'], os.environ['MUK_BACKUP_RECIPIENT'], candidate)
            require(migrations() == before, 'Migration state changed during backup')
            with candidate.open('rb') as stream:
                os.fsync(stream.fileno())
            evidence = transport.manifest_for(backup_id, candidate)
            os.link(candidate, encrypted)
            sync_directory(staging)
        update(path, record, 'started', capture_completed_at=stamp(), capture_seconds=round(monotonic()-started, 3),
               migrations_sha256=before, ciphertext=evidence)
    except BaseException:
        update(path, record, 'interrupted', failure='capture_incomplete')
        raise
    return resume(path, staging, bound)


def resume(path, staging, bound):
    record = read(path)
    require(record['state'] in {'started', 'uploaded', 'interrupted'} and record['binding'] == bound
            and record['attempts'] < 5 and 'ciphertext' in record, 'No resumable encrypted backup')
    backup_id = record['backup_id']
    encrypted = protected(staging / (backup_id+'.age'))
    transport.verify_manifest(backup_id, record['ciphertext'], encrypted)
    started = monotonic()
    update(path, record, record['state'], attempts=record['attempts'] + 1)
    try:
        with tempfile.TemporaryDirectory(dir=staging, prefix='.publish-') as temporary:
            prefix = transport.remote_prefix(os.environ['MUK_BACKUP_REMOTE'])
            evidence = transport.publish_encrypted(prefix, backup_id, encrypted, Path(temporary),
                                                   uploaded=lambda: update(path, record, 'uploaded', uploaded_at=stamp()))
        require(evidence == record['ciphertext'], 'Uploaded data differs from the capture')
        update(path, record, 'verified', verified_at=stamp(), transfer_seconds=round(monotonic()-started, 3), failure=None)
    except BaseException:
        update(path, record, 'interrupted', failure='transport_incomplete')
        raise
    return record


def chosen(record, *, retained=True):
    wanted = {'retained'} if retained else {'verified', 'retained'}
    require(record['state'] in wanted and record.get('verified_at') and record.get('ciphertext'), 'Backup is not a recovery point')
    if retained:
        validate_retention(record, record['retention'])


def inspect_remote(record, staging):
    chosen(record, retained=False)
    prefix = transport.remote_prefix(os.environ['MUK_BACKUP_REMOTE'])
    require(hashlib.sha256(prefix.encode()).hexdigest() == record['binding']['remote_sha256'], 'Wrong remote')
    with tempfile.TemporaryDirectory(dir=staging, prefix='.integrity-') as temporary:
        fetched = transport.fetch_backup(prefix, record['backup_id'], Path(temporary)/'archive.age', staging=staging)
    require(fetched == record['ciphertext'], 'Remote catalogue binding differs')
    return {'status': 'verified', 'kind': record['binding']['kind'], 'backup_id': record['backup_id'],
            'ciphertext_bytes': fetched['ciphertext_bytes'], 'sha256': fetched['sha256'], 'format': 1, 'verified_at': stamp()}


def signed_proof(path, key):
    key = protected(key)
    if os.environ.get('GITHUB_ACTIONS') != 'true' or not os.environ.get('PGDATABASE','').startswith('muk_07d_'):
        require(key == Path('/etc/mukyakazze/trust/retention.pem') and key.stat().st_uid == key.parent.stat().st_uid == 0
                and not key.parent.stat().st_mode & 0o022, 'Expected independently provisioned retention trust key')
    signature = protected(path.with_suffix(path.suffix+'.sig'))
    # Verify and parse one bounded snapshot, even if the proof path changes.
    raw = read_record_bytes(path)
    transport.run(['openssl','dgst','-sha256','-verify',str(key),'-signature',str(signature)],
                  input=raw, stdout=subprocess.DEVNULL)
    return decode_record(raw)


def recovery_digest(record):
    names = ('format','backup_id','binding','capture_started_at','capture_completed_at','migrations_sha256','ciphertext')
    immutable = {key: record[key] for key in names}
    return hashlib.sha256(json.dumps(immutable, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def valid_version(version):
    return isinstance(version, str) and 1 <= len(version) <= 256 and version != 'null'


def validate_retention(record, proof):
    require(set(proof) == {'backup_id', 'catalogue_sha256', 'archive_version', 'marker_version', 'retained_until', 'mode'}
            and proof['backup_id'] == record['backup_id'] and proof['catalogue_sha256'] == recovery_digest(record)
            and proof['mode'] == 'COMPLIANCE' and parse_time(proof['retained_until']) > utc()
            and all(valid_version(proof[k]) for k in ('archive_version','marker_version')),
            'Retention proof does not cover this verified record')


def retain(path, proof):
    record = read(path)
    require(record['state'] == 'verified', 'Retention requires a verified transport')
    validate_retention(record, proof)
    update(path, record, 'retained', retention=proof)
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('capture','resume','inspect','retain','expire'))
    p.add_argument('--root', required=True, type=Path)
    p.add_argument('--staging', type=Path)
    p.add_argument('--profile', choices=KINDS)
    p.add_argument('--release', type=Path)
    p.add_argument('--id')
    p.add_argument('--proof', type=Path)
    p.add_argument('--retention-key', type=Path)
    p.add_argument('--receipt', type=Path)
    p.add_argument('--health', type=Path)
    a = p.parse_args()
    os.umask(0o077)
    try:
        root = protected(a.root, directory=True)
        path = entry(root, a.id or '') if a.action != 'capture' else None
        if a.action == 'inspect':
            if a.health:
                protected(a.health.parent, directory=True)
            report = inspect_remote(read(path), protected(a.staging, directory=True))
            if a.receipt:
                protected(a.receipt.parent, directory=True)
                receipt = {key: value for key, value in report.items() if key != 'status'}
                durable(a.receipt, receipt)
            if a.health:
                durable(a.health, {'status': 'verified', 'checked_at': stamp()})
            print(json.dumps({'status': report['status']}))
            return
        with locked(root):
            if a.action in ('capture','resume'):
                staging = protected(a.staging, directory=True)
                bound = identity(a.release, staging, a.profile)
                record = capture(root, staging, bound) if a.action == 'capture' else resume(path, staging, bound)
            elif a.action == 'retain':
                record = retain(path, signed_proof(a.proof, a.retention_key))
            else:
                record = read(path)
                require(record['state'] == 'retained' and parse_time(record['retention']['retained_until']) <= utc(),
                        'Verified retention has not expired')
                update(path, record, 'expired')
        print(json.dumps({'backup_id': record['backup_id'], 'state': record['state']}))
    except (AttributeError, ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        if a.action == 'inspect' and a.health:
            try:
                protected(a.health.parent, directory=True)
                durable(a.health, {'status': 'unverified', 'checked_at': stamp()})
            except (ValueError, OSError):
                pass
        p.exit(1, 'Backup catalogue operation failed. Review protected state and staging.\n')


if __name__ == '__main__':
    main()
