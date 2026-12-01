"""Fence copied authentication state on an isolated admin recovery database."""
from hashlib import sha256
import json
import os
import re

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from accounts.models import AuditEvent
from accounts.services import audit
from accounts.strong_auth import quarantine_restored_security


class Command(BaseCommand):
    help = 'Verify and quarantine a restored admin database before it serves traffic.'

    def add_arguments(self, parser):
        parser.add_argument('--migration-sha256', required=True)
        parser.add_argument('--archive-sha256', required=True)

    @transaction.atomic(durable=True)
    def handle(self, *args, migration_sha256, archive_sha256, **options):
        name = connection.settings_dict['NAME']
        if (os.getenv('MUK_ADMIN_RESTORE') != 'isolated' or not re.fullmatch(r'muk_recovery_admin_[a-z0-9_]{1,40}', name)
                or not all(re.fullmatch(r'[0-9a-f]{64}', value) for value in (migration_sha256, archive_sha256))):
            raise CommandError('Use the isolated admin recovery database and verified archive digests.')
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [726202607])
            cursor.execute('SELECT app, name FROM django_migrations ORDER BY app COLLATE "C", name COLLATE "C"')
            migration_rows = ''.join(f'{app}|{name}\n' for app, name in cursor)
        if not migration_rows or sha256(migration_rows.encode()).hexdigest() != migration_sha256:
            raise CommandError('Restored migration inventory differs from the verified checkpoint.')
        checkpoint = AuditEvent.objects.filter(action='admin_restore_quarantined')
        existing = checkpoint.exists()
        if existing and not checkpoint.filter(details__archive_sha256=archive_sha256).exists():
            raise CommandError('The isolated database contains a different recovery checkpoint.')
        if not existing:
            Session.objects.all().delete()
            quarantine_restored_security()
            audit(None, 'admin_restore_quarantined', archive_sha256=archive_sha256)
        self.stdout.write(json.dumps({'status':'quarantined', 'existing_checkpoint':existing}))
