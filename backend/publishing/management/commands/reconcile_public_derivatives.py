"""Inventory or quarantine unreferenced derivatives in disposable source storage."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
import re
import stat
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.directory import directory_lock
from editorial.custody import custody_lock
from publishing.filesystem import sync_directory
from publishing.magazine_source import derivative_root
from publishing.magazine_transport import MAGAZINE
from publishing.models import MagazineOutbox, MagazineRevision, MagazineStream, Outbox, Revision, Stream
from publishing.source import Conflict, lock_sources
from publishing.transport import EVENTS, send, sequence_digest
from publishing.wire import environment, image_root, key_bytes, magazine_environment

EVENT_NAME = re.compile(r'[0-9a-f]{64}\.png')
MAGAZINE_NAME = re.compile(r'(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-){2}[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')


def magazine_names(snapshot):
    detail = snapshot['detail']
    for key in ('cover', 'download'):
        asset = detail[key]
        if asset:
            yield '-'.join(str(UUID(value)) for value in (detail['id'], detail['revision'], asset['id'])), asset['sha256']


def event_names(snapshot):
    image = snapshot.get('image')
    if image:
        name = image['sha256'] + '.png'
        if not EVENT_NAME.fullmatch(name):
            raise CommandError('Unexpected event reference identity.')
        yield name, image['sha256']


@contextmanager
def regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise CommandError('Unexpected non-regular derivative file.')
        yield source, info


def evidence(quarantine, action, name, checksum):
    entry = json.dumps({'recorded_at': timezone.now().isoformat(), 'action': action, 'name': name, 'sha256': checksum}, sort_keys=True).encode() + b'\n'
    fd = os.open(quarantine / 'journal.jsonl', os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'ab') as target:
        if not stat.S_ISREG(os.fstat(target.fileno()).st_mode):
            raise CommandError('Invalid quarantine journal.')
        target.write(entry)
        target.flush()
        os.fsync(target.fileno())


class Command(BaseCommand):
    help = 'Dry-run inventory by default. Quarantine and restore require explicit disposable environment confirmation.'

    def add_arguments(self, parser):
        parser.add_argument('stream', choices=('events', 'magazine'))
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument('--quarantine', action='store_true')
        modes.add_argument('--restore', metavar='NAME')
        parser.add_argument('--confirm-environment')

    @transaction.atomic
    def handle(self, *args, **options):
        magazine = options['stream'] == 'magazine'
        if not settings.DEBUG or not (settings.PUBLIC_MAGAZINE if magazine else settings.EVENT_PUBLICATION):
            raise CommandError('A disposable operational publication profile is required.')
        if magazine:
            custody_lock()
            directory_lock()
        lock_sources()
        model = MagazineStream if magazine else Stream
        stream = model.objects.select_for_update().get(pk=1)
        expected = magazine_environment() if magazine else environment()
        bound = stream.environment if magazine else (expected if stream.sequence else '')
        if bound and bound != expected:
            raise CommandError('Source environment does not match the publication stream.')
        apply = options['quarantine'] or options['restore']
        if apply and (bound != expected or options['confirm_environment'] != expected):
            raise CommandError('Confirm the exact initialized disposable environment.')
        root = derivative_root() if magazine else image_root()
        if apply:
            try:
                with regular(root / '.disposable-environment') as (marker, _):
                    if marker.read(128).decode().strip() != expected:
                        raise CommandError('Disposable derivative marker does not match the environment.')
            except OSError as error:
                raise CommandError('Create the explicit disposable derivative marker after verifying the fixture root.') from error
        rule = MAGAZINE_NAME if magazine else EVENT_NAME
        name_reader = magazine_names if magazine else event_names
        revisions = MagazineRevision if magazine else Revision
        outbox = MagazineOutbox if magazine else Outbox
        references = {}

        def collect(snapshot):
            for name, digest in name_reader(snapshot):
                if references.setdefault(name, digest) != digest:
                    raise CommandError('Conflicting derivative hashes in source history.')

        for snapshot in revisions.objects.values_list('snapshot', flat=True).iterator():
            collect(snapshot)
        for entry in outbox.objects.values_list('entry', flat=True).iterator():
            operation = entry['operation']
            if operation['kind'] == 'release':
                collect(operation['edition'] if magazine else operation['snapshot'])
        protected = set(references)
        hold_file = root / '.derivative-holds'
        if hold_file.exists() or hold_file.is_symlink():
            with regular(hold_file) as (source, info):
                if info.st_size > 128 * 1024:
                    raise CommandError('Derivative hold manifest exceeds its size limit.')
                holds = set(source.read(128 * 1024 + 1).decode('ascii').splitlines())
            if not all(rule.fullmatch(name) for name in holds - {'unresolved'}):
                raise CommandError('Invalid derivative hold identity.')
            if 'unresolved' in holds and options['quarantine']:
                raise CommandError('Resolve the derivative hold before quarantine.')
            protected.update(holds - {'unresolved'})
        quarantine = root / '.quarantine'
        if quarantine.is_symlink() or (quarantine.exists() and not quarantine.is_dir()):
            raise CommandError('Invalid quarantine directory.')
        quarantine_names = {
            path.name for path in quarantine.iterdir()
            if rule.fullmatch(path.name) and stat.S_ISREG(path.lstat().st_mode)
        } if quarantine.exists() else set()
        missing = {name for name in protected if not (root / name).is_file() or (root / name).is_symlink()}
        if options['restore']:
            name = options['restore']
            if not rule.fullmatch(name) or name not in quarantine_names:
                raise CommandError('Select an existing quarantined derivative.')
            with regular(quarantine / name) as (source, info):
                checksum = sha256()
                for chunk in iter(lambda: source.read(65536), b''):
                    checksum.update(chunk)
                os.fsync(source.fileno())
            expected_hash = checksum.hexdigest()
            recorded_hash = references.get(name) if magazine else name.removesuffix('.png')
            if recorded_hash is not None and expected_hash != recorded_hash:
                raise CommandError('Derivative bytes do not match the recorded identity.')
            try:
                existing = (root / name).lstat()
            except FileNotFoundError:
                evidence(quarantine, 'restore-intent', name, expected_hash)
                os.link(quarantine / name, root / name, follow_symlinks=False)
            else:
                if not os.path.samestat(existing, info):
                    raise CommandError('A different file already occupies this identity.')
            # A previous attempt may have linked the file before its directory sync failed.
            sync_directory(root)
            evidence(quarantine, 'restored', name, expected_hash)
            self.stdout.write(json.dumps({'restored': name, 'sha256': expected_hash}))
            return
        inventory = {}
        for path in root.iterdir():
            if rule.fullmatch(path.name) and stat.S_ISREG(path.lstat().st_mode):
                inventory[path.name] = path.lstat().st_size
        candidates = sorted(set(inventory) - protected)
        if options['quarantine']:
            if missing:
                raise CommandError('Referenced derivatives are missing. Restore and reconcile before quarantine.')
            profile = MAGAZINE if magazine else EVENTS
            try:
                key = key_bytes('MUK_PUBLIC_MAGAZINE_KEY') if magazine else key_bytes()
                cursor = send(key, {'kind': 'status'}, profile, timeout=1)
                if (cursor['quarantine'] or
                        not stream.acknowledged <= cursor['sequence'] <= cursor['target'] <= stream.sequence or
                        stream.acknowledged_digest != sequence_digest(stream.acknowledged, profile) or
                        stream.digest != sequence_digest(stream.sequence, profile)):
                    raise Conflict('The trusted receiver history does not match the source acknowledgement.')
            except (ValueError, OSError) as error:
                raise CommandError('Reconcile the trusted receiver with this source before quarantine.') from error
        if options['quarantine'] and (candidates or quarantine.exists()):
            if candidates:
                quarantine.mkdir(mode=0o700, exist_ok=True)
            # Persist the quarantine directory entry and any prior interrupted unlink.
            sync_directory(root)
            for name in candidates:
                with regular(root / name) as (source, info):
                    checksum = sha256()
                    for chunk in iter(lambda: source.read(65536), b''):
                        checksum.update(chunk)
                    os.fsync(source.fileno())
                digest = checksum.hexdigest()
                evidence(quarantine, 'quarantine-intent', name, digest)
                try:
                    os.link(root / name, quarantine / name, follow_symlinks=False)
                except FileExistsError:
                    if not os.path.samestat(info, (quarantine / name).lstat()):
                        raise CommandError('Quarantine contains a different file for this identity.') from None
                sync_directory(quarantine)
                (root / name).unlink()
                sync_directory(root)
                evidence(quarantine, 'quarantined', name, digest)
        self.stdout.write(json.dumps({
            'environment': expected, 'protected': len(protected), 'missing': sorted(missing),
            'recoverable_from_quarantine': sorted(missing & quarantine_names), 'file_count': len(inventory),
            'bytes': sum(inventory.values()), 'candidate_bytes': sum(inventory[name] for name in candidates),
            'candidates': candidates, 'quarantined': options['quarantine'],
        }))
