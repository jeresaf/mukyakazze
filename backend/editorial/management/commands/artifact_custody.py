import json
import os
from pathlib import Path
import subprocess
import tarfile
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection

from editorial.custody import adopt, purge, reconcile
from editorial.custody_backup import pack, restore, verify_restored
from editorial.models import ArtifactVersion, RenderJob
from editorial.render_storage import open_directory, require


class Command(BaseCommand):
    help = 'Operate private artifact custody as an authorized Linux operator.'

    def add_arguments(self, parser):
        actions = parser.add_subparsers(dest='action', required=True)
        adoption = actions.add_parser('adopt')
        adoption.add_argument('job', type=UUID)
        scan = actions.add_parser('reconcile')
        scan.add_argument('--remove-failed', nargs=2, type=UUID, metavar=('JOB', 'ATTEMPT'))
        scan.add_argument('--partial', action='store_true')
        deletion = actions.add_parser('delete')
        deletion.add_argument('version', type=UUID)
        deletion.add_argument('--token', type=UUID)
        deletion.add_argument('--apply', action='store_true')
        for action in ('pack', 'restore', 'verify-restore'):
            actions.add_parser(action).add_argument('archive', type=Path)

    def handle(self, **options):
        component = getattr(settings, 'MAGAZINE_COMPONENT', None)
        if component == 'web' or (component == 'backup' and options['action'] != 'pack'):
            raise CommandError('This custody operation requires its dedicated operator component.')
        if os.name != 'posix' or os.getuid() == 0:
            raise CommandError('Use a dedicated nonroot Linux operator.')
        os.umask(0o027 if options['action'] == 'restore' else 0o077)
        try:
            result = self.dispatch(options)
            self.stdout.write(json.dumps(result, default=str, sort_keys=True))
        except (ArtifactVersion.DoesNotExist, RenderJob.DoesNotExist):
            raise CommandError('Custody record is unavailable.') from None
        except (ValueError, TypeError, KeyError, AttributeError, tarfile.TarError, RecursionError):
            raise CommandError('Custody operation refused. Verify the requested state, integrity and capacity.') from None
        except (OSError, DatabaseError, subprocess.SubprocessError):
            raise CommandError('Custody storage or database operation failed. Inspect the durable state.') from None

    def dispatch(self, options):
        action = options['action']
        if action == 'adopt':
            version = adopt(options['job'])
            return {'version': str(version.pk), 'sha256': version.manifest_sha256}
        if action == 'reconcile':
            ids = options['remove_failed']
            return reconcile(remove_orphan=(ids[0].hex, ids[1].hex, options['partial']) if ids else None)
        if action == 'delete':
            token = options['token']
            if not options['apply'] and token is None:
                token = ArtifactVersion.objects.values_list('deletion_token', flat=True).get(pk=options['version'])
            return {**purge(options['version'], token, apply=options['apply']), 'token': str(token)}
        archive = options['archive'].absolute()
        require(archive.parent.resolve() == archive.parent and not archive.is_symlink(), 'Use a canonical archive path.')
        with open_directory(archive.parent):
            pass
        if action == 'pack':
            expected_db = os.getenv('PGDATABASE')
            require(not expected_db or expected_db == connection.settings_dict['NAME'], 'Backup database mismatch.')
            require(not archive.exists(), 'Backup destination already exists.')
            return pack(archive)
        return restore(archive) if action == 'restore' else verify_restored(archive)
