"""Coordinated PostgreSQL and artifact recovery archives for encrypted transport."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import connection, transaction

from accounts.models import AuditEvent
from accounts.services import audit
from .custody import Lifecycle, custody_lock, expected_inventory, verify_version
from .models import ArtifactVersion, RenderJob
from .publication import quarantine_restored_publications
from .render_storage import (CHUNK, MAX_ATTEMPTS_SCAN, MAX_OUTPUT, RESTORE_MARKER, PosixCustody, artifact_mime,
                             bounded_names, copy_digest, open_directory, open_regular, require)
from .snapshot_contract import canonical_bytes

INDEX_LIMIT = 32 * 1024 * 1024
DUMP_LIMIT = 2 * 1024**3
TIMEOUT = 3600
FORMAT = 'mukyakazze.custody-recovery/1'


def versions():
    require(not RenderJob.objects.filter(state=RenderJob.State.SUCCEEDED, custody__isnull=True).exists(),
            'Adopt retained render artifacts before backup.')
    require(not ArtifactVersion.objects.filter(state=Lifecycle.DELETING).exists(),
            'Reconcile interrupted custody deletion before backup.')
    rows = list(ArtifactVersion.objects.exclude(state=Lifecycle.DELETED).select_related('job')
                .order_by('job_id')[:MAX_ATTEMPTS_SCAN + 1])
    require(len(rows) <= MAX_ATTEMPTS_SCAN, 'Recovery inventory exceeds bounds.')
    return rows


def index_versions(rows):
    return [{'job': str(row.job_id), 'attempt': str(row.id), 'manifest_sha256': row.manifest_sha256,
             'files': list(expected_inventory(row).values())} for row in rows]


def verify_storage(storage, rows, *, restoring=False):
    entries, _ = storage.inventory(restoring=restoring)
    require({(job, attempt, partial) for job, attempt, partial, _ in entries} ==
            {(row.job_id.hex, row.id.hex, False) for row in rows}, 'Recovery inventory differs from storage.')
    for row in rows:
        verify_version(storage, row)


def database_environment():
    cfg = connection.settings_dict
    env = {**os.environ, 'PGDATABASE': cfg['NAME'], 'PGUSER': cfg['USER'], 'PGPASSWORD': cfg['PASSWORD'],
           'PGHOST': cfg['HOST'], 'PGPORT': str(cfg['PORT'] or 5432), 'PGCONNECT_TIMEOUT': '10'}
    if not cfg['PASSWORD']:
        env.pop('PGPASSWORD')
    for key in ('sslmode', 'sslrootcert', 'sslcert', 'sslkey'):
        if key in cfg['OPTIONS']:
            env['PG' + key.upper()] = str(cfg['OPTIONS'][key])
    return env


def database_command(tool, arguments, **io):
    try:
        subprocess.run([tool, '--no-password', *arguments], env=database_environment(), check=True, timeout=TIMEOUT,
                       stderr=subprocess.DEVNULL, **io)
    except (OSError, subprocess.SubprocessError):
        raise ValueError(tool + ' failed. Inspect restricted operator diagnostics.') from None


def dump_database(snapshot, path):
    end = monotonic() + TIMEOUT
    with path.open('xb') as output, subprocess.Popen(
        ['pg_dump', '--no-password', '--format=custom', '--snapshot=' + snapshot],
        env=database_environment(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
    ) as process, selectors.DefaultSelector() as ready:
        ready.register(process.stdout, selectors.EVENT_READ)
        size = 0
        try:
            while ready.select(max(0, end - monotonic())):
                require(monotonic() < end, 'Database capture timed out.')
                block = process.stdout.read(CHUNK)
                if not block:
                    break
                size += len(block)
                require(size <= DUMP_LIMIT, 'Database dump exceeds capacity.')
                output.write(block)
            require(process.wait(timeout=max(0, end - monotonic())) == 0 and size > 0, 'Database capture failed.')
        except BaseException:
            process.kill()
            raise


def restore_database(path):
    with path.open('rb') as source:
        database_command('pg_restore', ['--exit-on-error', '--single-transaction', '--no-owner', '--no-privileges',
                                        '--dbname=' + connection.settings_dict['NAME']], stdin=source, stdout=subprocess.DEVNULL)


def item_path(job, attempt, name):
    return f'objects/{job}/{attempt}/{name}'


def tar_entry(archive, path, size, source, expected=None):
    class VerifiedSource:
        digest = sha256()

        def read(self, length):
            block = source.read(length)
            self.digest.update(block)
            return block

    item = tarfile.TarInfo(path)
    item.size, item.mode = size, 0o600
    reader = VerifiedSource()
    archive.addfile(item, reader)
    require(expected is None or reader.digest.hexdigest() == expected, 'Recovery source changed during capture.')


@transaction.atomic(durable=True)
def pack(destination, *, dump=dump_database):
    """Hold the custody fence across the exported DB snapshot and byte capture."""
    from io import BytesIO

    custody_lock()
    storage = PosixCustody()
    rows = versions()
    items = index_versions(rows)
    verify_storage(storage, rows)
    require(sum(row.size for row in rows) <= settings.CUSTODY_CAPACITY_BYTES, 'Recovery inputs exceed capacity.')
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_export_snapshot()')
        snapshot = cursor.fetchone()[0]
    with TemporaryDirectory(prefix='muk-custody-', dir=destination.parent) as temp:
        database, staged = Path(temp) / 'database.dump', Path(temp) / 'archive.tar'
        dump(snapshot, database)
        with database.open('rb') as source:
            size, digest = copy_digest(source, DUMP_LIMIT)
        index = canonical_bytes({'schema': FORMAT, 'database': {'size': size, 'sha256': digest}, 'versions': items})
        require(len(index) <= INDEX_LIMIT, 'Recovery manifest exceeds capacity.')
        with tarfile.open(staged, 'x', format=tarfile.USTAR_FORMAT) as archive:
            tar_entry(archive, 'recovery.json', len(index), BytesIO(index))
            with database.open('rb') as source:
                tar_entry(archive, 'database.dump', size, source, digest)
            for version, entry in zip(rows, items, strict=True):
                with storage.open_version(version.job_id, version.id) as stored:
                    for item in entry['files']:
                        with stored.read(item['name'], item['size']) as source:
                            tar_entry(archive, item_path(version.job_id.hex, version.id.hex, item['name']),
                                      item['size'], source, item['sha256'])
        with staged.open('rb') as stream:
            os.fsync(stream.fileno())
        os.link(staged, destination)
        with open_directory(destination.parent) as directory:
            os.fsync(directory)
    return {'versions': len(items), 'manifest_sha256': sha256(index).hexdigest()}


def next_member(archive, path, size):
    item = archive.next()
    require(item is not None and item.name == path and item.isfile() and item.size == size,
            'Missing, unexpected or mismatched archive member.')
    return archive.extractfile(item)


def valid_file(item, limit):
    return (isinstance(item, dict) and type(item.get('size')) is int and 0 < item['size'] <= limit
            and isinstance(item.get('sha256'), str) and re.fullmatch(r'[0-9a-f]{64}', item['sha256']))


def read_index(archive):
    member = archive.next()
    require(member is not None and member.name == 'recovery.json' and member.isfile()
            and 0 < member.size <= INDEX_LIMIT, 'Invalid recovery manifest member.')
    with archive.extractfile(member) as data:
        raw = data.read(INDEX_LIMIT + 1)
    index = json.loads(raw)
    require(isinstance(index, dict) and index.get('schema') == FORMAT and canonical_bytes(index) == raw
            and valid_file(index.get('database'), DUMP_LIMIT), 'Invalid recovery manifest.')
    listing = index.get('versions')
    require(isinstance(listing, list) and len(listing) <= MAX_ATTEMPTS_SCAN, 'Invalid recovery inventory.')
    keys, total = set(), 0
    for entry in listing:
        job, attempt = UUID(entry['job']), UUID(entry['attempt'])
        require(job not in keys and str(job) == entry['job'] and str(attempt) == entry['attempt'],
                'Invalid recovery version identity.')
        keys.add(job)
        names = set()
        require(isinstance(entry['files'], list) and 1 <= len(entry['files']) <= 62, 'Invalid recovery file count.')
        for item in entry['files']:
            name = item['name']
            require(isinstance(name, str) and artifact_mime(name) == item['mime'] and artifact_mime(name)
                    and name not in names and valid_file(item, MAX_OUTPUT), 'Invalid recovery file metadata.')
            names.add(name)
            total += item['size']
            require(total <= settings.CUSTODY_CAPACITY_BYTES, 'Recovery inventory exceeds capacity.')
    return index, sha256(raw).hexdigest(), total


def copy_member(archive, path, item, target):
    with next_member(archive, path, item['size']) as source:
        require(copy_digest(source, item['size'], target) == (item['size'], item['sha256']),
                'Recovery member failed integrity verification.')


def isolated_target():
    require(os.getenv('MUK_CUSTODY_RESTORE') == 'isolated'
            and re.fullmatch(r'muk_custody_restore_[a-zA-Z0-9_]{1,40}', connection.settings_dict['NAME']),
            'Restore requires an explicitly isolated database and custody root.')


def verify_recovery(storage, index):
    rows = versions()
    require(index_versions(rows) == index['versions'], 'Restored database and recovery manifest differ.')
    verify_storage(storage, rows, restoring=True)


def activate_recovery(storage, root, index, digest):
    from accounts.strong_auth import quarantine_restored_security

    with transaction.atomic(durable=True):
        custody_lock()
        verify_recovery(storage, index)
        # Preserve job session-generation bindings, but require a fresh login.
        Session.objects.all().delete()
        if not AuditEvent.objects.filter(action='artifact_custody_restored', details__manifest_sha256=digest).exists():
            # An archive predating the account security migration has no factors to quarantine.
            if 'accounts_accountsecurity' in connection.introspection.table_names():
                quarantine_restored_security()
            quarantine_restored_publications()
            audit(None, 'artifact_custody_restored', manifest_sha256=digest, versions=len(index['versions']))
    os.unlink(RESTORE_MARKER, dir_fd=root)
    os.fsync(root)


def restore(source, *, restore_dump=restore_database):
    isolated_target()
    require(not connection.introspection.table_names(), 'Restore requires an empty database.')
    storage = PosixCustody()
    staging = Path(os.getenv('MUK_RESTORE_STAGING') or Path(source).absolute().parent)
    require(staging.resolve(strict=True) == staging and staging.is_dir() and not staging.stat().st_mode & 0o077,
            'Restore requires private canonical staging.')
    with open_directory(storage.root) as root, tarfile.open(source, 'r:', ignore_zeros=False) as archive:
        require(not bounded_names(root, 1), 'Restore requires an empty custody root.')
        index, digest, total = read_index(archive)
        disk = os.fstatvfs(root)
        spool = os.statvfs(staging)
        dump_size = index['database']['size']
        inode_need = 1 + sum(2 + len(entry['files']) for entry in index['versions'])
        shared = storage.root.stat().st_dev == staging.stat().st_dev
        require(total + (dump_size if shared else 0) <= disk.f_bavail * disk.f_frsize
                and dump_size <= spool.f_bavail * spool.f_frsize
                and disk.f_favail >= inode_need + (2 if shared else 0) and spool.f_favail >= 2,
                'Insufficient restore blocks or inodes.')
        fd = os.open(RESTORE_MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root)
        with os.fdopen(fd, 'w', encoding='ascii') as marker:
            marker.write(digest)
            marker.flush()
            os.fsync(marker.fileno())
        os.fsync(root)
        with TemporaryDirectory(prefix='muk-restore-', dir=staging) as temp:
            database = Path(temp) / 'database.dump'
            with database.open('xb') as output:
                copy_member(archive, 'database.dump', index['database'], output)
            for entry in index['versions']:
                job, attempt = UUID(entry['job']), UUID(entry['attempt'])
                with storage.stage_version(job, attempt, restoring=True) as target:
                    for item in entry['files']:
                        with target.write(item['name']) as output:
                            copy_member(archive, item_path(job.hex, attempt.hex, item['name']), item, output)
            end = archive.offset
            require(archive.next() is None, 'Unexpected trailing recovery member.')
            archive.fileobj.seek(end)
            padding_limit = tarfile.RECORDSIZE + tarfile.BLOCKSIZE
            padding = archive.fileobj.read(padding_limit + 1)
            require(1024 <= len(padding) <= padding_limit and (end + len(padding)) % tarfile.RECORDSIZE == 0
                    and not any(padding),
                    'Unexpected data after the recovery inventory.')
            restore_dump(database)
        activate_recovery(storage, root, index, digest)
    return {'versions': len(index['versions']), 'manifest_sha256': digest}


def verify_restored(source):
    isolated_target()
    storage = PosixCustody()
    with open_directory(storage.root) as root, tarfile.open(source, 'r:') as archive:
        index, digest, _ = read_index(archive)
        with open_regular(root, RESTORE_MARKER, 64) as marker:
            require(marker.read() == digest.encode('ascii'), 'Recovery identity differs from the pending restore.')
        activate_recovery(storage, root, index, digest)
    return {'versions': len(index['versions']), 'manifest_sha256': digest}
