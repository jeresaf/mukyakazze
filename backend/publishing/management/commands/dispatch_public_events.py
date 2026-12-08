import time
from http.client import HTTPException

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, DatabaseError

from publishing.source import Conflict
from publishing.transport import synchronize
from publishing.wire import environment, key_bytes


class Command(BaseCommand):
    help = 'Dispatch the explicitly enabled disposable operational event stream.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        key = key_bytes()
        environment()
        unhealthy = False
        while True:
            try:
                close_old_connections()
                caught_up = synchronize(key)
                if unhealthy:
                    self.stdout.write('Operational event dispatch recovered.')
                unhealthy = False
                if options['once']:
                    return
                time.sleep(1.5 if caught_up else 0.05)
            except (Conflict, OSError, DatabaseError, ValueError, KeyError, HTTPException):
                if options['once']:
                    raise CommandError('Operational event dispatch unavailable.') from None
                if not unhealthy:
                    self.stderr.write('Operational event dispatch unavailable.')
                unhealthy = True
                time.sleep(2)
